"""Crop the Environment Agency's 2009 vertical aerial photos to each region, as an ordinary GeoTIFF the pipeline
reads with rasterio: data/cache/<region>/aerial_rgb_2009.tif (RGB at 25 cm, JPEG, with an internal mask where the
flight did not reach). Roof materials come from it (vuckfield/aerial.py, D35).

The photos are published as 10 cm ECW in one zip per 5 km OS tile (~300-430 MB each), and reading ECW needs a GDAL
built with the ECW driver, which pip cannot install (QGIS's GDAL has it). So this is a one-off per region, run where
QGIS is installed; the pipeline and CI read only its output, which the CI seed carries (publish_source_data.py).
Re-run it after adding a region or changing a bbox, then refresh the seed.

Usage (from pipeline/):
  python tools/aerial_photos.py [--download] [--gdal DIR] [region ...]   # default: every region

--download fetches a missing tile zip into data/cache/survey/ through the EA survey API; --gdal is the folder
holding gdal_translate (default: QGIS's bin on Windows, else PATH).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
from vuckfield import sources  # noqa: E402
from vuckfield.region import CACHE_DIR, REGIONS_DIR, Region, bng_to_lonlat  # noqa: E402

SURVEY_DIR = CACHE_DIR / "survey"
SEARCH_URL = "https://environment.data.gov.uk/tiles/collections/survey/search"
PRODUCT, YEAR = "vertical_aerial_photography_tiles_rgb", "2009"
RES_M = 0.25        # 10 cm averaged 2.5 x 2.5: plenty for a roof's colour, a sixth of the size
MARGIN_M = sources.DTM_MARGIN_M  # the same reach as the LIDAR, so a footprint on the edge is still covered
EDGE_DARK, EDGE_ERODE_M = 20, 1.0


def os_tile(e: float, n: float) -> str:
    """The 5 km OS tile holding BNG (e, n), named as the EA names its zips: TQ4515 (= TQ41ne)."""
    e100, n100 = int(e // 100_000), int(n // 100_000)
    l1 = (19 - n100) - (19 - n100) % 5 + (e100 + 10) // 5  # 500 km square
    l2 = (19 - n100) * 5 % 25 + e100 % 5                    # 100 km square
    letter = lambda k: chr(65 + k + (k > 7))  # noqa: E731 - the grid has no I
    de, dn = int(e % 100_000), int(n % 100_000)
    return (f"{letter(l1)}{letter(l2)}{de // 10_000}{5 if de % 10_000 >= 5000 else 0}"
            f"{dn // 10_000}{5 if dn % 10_000 >= 5000 else 0}")


def tiles(region: Region, margin: float = MARGIN_M) -> list[str]:
    out = set()
    for e in range(int((region.min_e - margin) // 5000), int((region.max_e + margin) // 5000) + 1):
        for n in range(int((region.min_n - margin) // 5000), int((region.max_n + margin) // 5000) + 1):
            out.add(os_tile(e * 5000 + 1, n * 5000 + 1))
    return sorted(out)


def zip_path(tile: str) -> Path:
    return SURVEY_DIR / f"vap_rgb_{YEAR}_{tile}.zip"


def download(region: Region, tile: str, product: str = PRODUCT, year: str = YEAR,
             dest: Path | None = None) -> Path | None:
    """Find the tile's zip of `product` (default: the 2009 RGB photos) through the survey search (POST a WGS84
    polygon) and download it to `dest` (default: zip_path). tools/point_classes.py fetches the point cloud."""
    w, s, e, n = region.bbox_lonlat(MARGIN_M)
    poly = {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}
    r = requests.post(SEARCH_URL, data=json.dumps(poly), timeout=60,
                      headers={"Content-Type": "application/geo+json", "User-Agent": sources.USER_AGENT})
    r.raise_for_status()
    hits = [x["uri"] for x in r.json()["results"]
            if x["product"]["id"] == product and x["year"]["id"] == year and x["tile"]["id"] == tile]
    if not hits:
        return None
    dest = dest or zip_path(tile)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(".zip.part")
    with requests.get(hits[0], stream=True, timeout=600, headers={"User-Agent": sources.USER_AGENT}) as resp:
        resp.raise_for_status()
        with open(part, "wb") as f:
            for chunk in resp.iter_content(1 << 20):
                f.write(chunk)
    with zipfile.ZipFile(part) as zf:
        bad = zf.testzip()
    if bad is not None:
        raise SystemExit(f"{part}: {bad} is corrupt; delete it and download again")
    part.replace(dest)
    return dest


def gdal_env(gdal_dir: str | None) -> tuple[dict, str]:
    """Environment and bin folder for a GDAL that reads ECW: --gdal, else QGIS's on Windows, else PATH."""
    env = dict(os.environ)
    if gdal_dir is None and os.name == "nt":
        found = sorted(glob.glob("C:/Program Files/QGIS*/bin/gdal_translate.exe"))
        gdal_dir = str(Path(found[-1]).parent) if found else None
    if gdal_dir is None:
        exe = shutil.which("gdal_translate")
        if exe is None:
            raise SystemExit("no gdal_translate: install QGIS (its GDAL reads ECW) or pass --gdal")
        return env, str(Path(exe).parent)
    plugins = Path(gdal_dir).parent / "apps" / "gdal" / "lib" / "gdalplugins"
    if plugins.is_dir():
        env["GDAL_DRIVER_PATH"] = str(plugins)
    env["PATH"] = gdal_dir + os.pathsep + env.get("PATH", "")
    return env, gdal_dir


def crop(region: Region, zips: list[Path], env: dict, bindir: str, out: Path) -> bool:
    """Mosaic every ECW in `zips`, average it to RES_M over the region (+ margin), write a JPEG GeoTIFF whose mask
    is the photo's coverage. False (and nothing written) where the photos miss the region."""
    ecws = [f"/vsizip/{z.as_posix()}/{m}" for z in zips for m in zipfile.ZipFile(z).namelist()
            if m.lower().endswith(".ecw")]
    exe = lambda name: str(Path(bindir) / name)  # noqa: E731
    with tempfile.TemporaryDirectory() as tmp:
        vrt, warped = Path(tmp) / "photos.vrt", Path(tmp) / "warped.tif"
        lst = Path(tmp) / "inputs.txt"
        lst.write_text("\n".join(ecws))
        run = lambda *args: subprocess.run([*args], env=env, check=True, capture_output=True)  # noqa: E731
        # Outside the flight the ECWs are black: a pixel black in all three bands is no photo.
        run(exe("gdalbuildvrt"), "-q", "-b", "1", "-b", "2", "-b", "3", "-input_file_list", str(lst), str(vrt))
        m = MARGIN_M
        run(exe("gdalwarp"), "-q", "-te", *(str(v) for v in (region.min_e - m, region.min_n - m,
                                                              region.max_e + m, region.max_n + m)),
            "-tr", str(RES_M), str(RES_M), "-r", "average", "-srcnodata", "0 0 0", "-wo", "UNIFIED_SRC_NODATA=YES",
            "-dstalpha", "-co", "TILED=YES", str(vrt), str(warped))
        return finish(warped, out)


def finish(warped: Path, out: Path) -> bool:
    """RGBA (alpha: some photo under the pixel) -> the JPEG GeoTIFF with its coverage mask. ECW blurs the flight's
    edge into near-black specks, so a pixel is photo only if some band is over EDGE_DARK (the darkest shadow in
    the photos is ~40) and it lies over EDGE_ERODE_M inside the covered area."""
    import rasterio
    from scipy import ndimage
    with rasterio.open(warped) as ds:
        rgba, profile = ds.read(), ds.profile
    covered = (rgba[3] > 0) & (rgba[:3].max(axis=0) > EDGE_DARK)
    px = max(1, round(EDGE_ERODE_M / RES_M))
    # Open (drop specks), then pull back from the flight's edge; the crop's own border is not an edge.
    opened = ndimage.binary_dilation(ndimage.binary_erosion(covered, iterations=px, border_value=1),
                                     iterations=px) & covered
    covered = ndimage.binary_erosion(opened, iterations=px, border_value=1)
    if not covered.any():
        return False
    out.parent.mkdir(parents=True, exist_ok=True)
    profile.update(count=3, compress="jpeg", photometric="ycbcr", jpeg_quality=90, tiled=True, blockxsize=256,
                   blockysize=256, nodata=None)
    profile.pop("alpha", None)
    with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
        with rasterio.open(out, "w", **profile) as dst:
            dst.write(rgba[:3])
            dst.write_mask(covered.astype("uint8") * 255)
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("regions", nargs="*")
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--gdal")
    args = ap.parse_args()
    env, bindir = gdal_env(args.gdal)
    for rid in args.regions or sorted(p.stem for p in REGIONS_DIR.glob("*.json")):
        region = Region.load(rid)
        zips = []
        for tile in tiles(region):
            z = zip_path(tile)
            if not z.exists() and args.download:
                print(f"{rid}: downloading {tile} ...")
                z = download(region, tile) or z
            if z.exists():
                zips.append(z)
            else:
                print(f"{rid}: no {YEAR} photo zip for {tile} ({z.name}; --download fetches it)")
        out = region.cache_dir / sources.AERIAL_FILE
        if zips and crop(region, zips, env, bindir, out):
            print(f"{rid}: {out} ({out.stat().st_size / 1e6:.1f} MB) from {[z.name for z in zips]}")
        else:
            print(f"{rid}: the {YEAR} photos do not cover it; roofs keep their tag or default materials")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
