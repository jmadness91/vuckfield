"""Bin the Environment Agency's 2020 National LIDAR Programme point cloud into a small raster per region, which the
pipeline reads with rasterio: data/cache/<region>/point_classes_2020.tif, 0.5 m cells over the region plus the
LIDAR margin, four bands of point counts (uint8) by the survey's own classification:

  1  building          class 6
  2  low               ground (2), low and medium vegetation (3, 4): returns within ~2 m of the ground
  3  high vegetation   class 5: the canopy, the only thing that can hide a roof
  4  unclassified      class 1: nearly all raised (roof edges, walls, cars, fences; review of D44)

Building outlines are checked against it (vuckfield/outlines.py, D44). And beside it, on the same grid,
point_tops_2020.tif (uint16): per cell, the highest return of a pulse that came back more than once (the laser saw
through something there: scaffolding, rails, branches, wires), in cm above the region's DTM, 0 where there is none.
A 2020 shell's deck (walls up, no roof) is told from a flat roof by the scaffold rails standing on it (#59).
And veg_tops_2020.tif (uint16, the same grid): per cell, the highest return the survey classed as vegetation (low,
medium or high: classes 3, 4 and 5), in cm above the region's DTM, 0 where there is none. Hedges and shrubs are drawn
from it (vuckfield/hedges.py, #158): vegetation only, so roof edges, fences and cars beside them drop out.

The point cloud is published as one LAZ of ~250-280 MB per 5 km OS tile (flown 2020-01-20, ~2.2-2.5 points/m^2),
and reading LAZ needs laspy[lazrs], which the pipeline does not. So this is a one-off per region, like
tools/aerial_photos.py; the pipeline and CI read only its output, which the CI seed carries
(publish_source_data.py). Re-run it after adding a region or changing a bbox, then refresh the seed.

Usage (from pipeline/, with laspy[lazrs] installed):
  python tools/point_classes.py [--download] [--out DIR] [region ...]   # default: every region

--download fetches a missing tile zip into data/cache/survey/ through the EA survey API; --out writes
DIR/<region>/<file> instead of into data/cache.
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aerial_photos  # noqa: E402  (tools/: the OS tile names and the survey download)
from aerial_photos import ROOT, SURVEY_DIR, tiles  # noqa: E402

sys.path.insert(0, str(ROOT / "pipeline"))
from vuckfield import sources  # noqa: E402
from vuckfield.region import REGIONS_DIR, Region  # noqa: E402
from vuckfield.terrain import Terrain  # noqa: E402

PRODUCT, YEAR = "national_lidar_programme_point_cloud", "2020"
RES_M = 0.5
MARGIN_M = sources.DTM_MARGIN_M  # the same reach as the LIDAR rasters
BANDS = {"building": (6,), "low": (2, 3, 4), "high_vegetation": (5,), "unclassified": (1,)}
VEGETATION = (3, 4, 5)  # low, medium and high vegetation (veg_tops_2020.tif)
CHUNK = 5_000_000


def zip_path(tile: str) -> Path:
    return SURVEY_DIR / f"nlp_pc_{YEAR}_{tile}.zip"


def laz_path(tile: str) -> Path | None:
    """The tile's LAZ, extracted from its zip into data/cache/survey/laz/ on first use."""
    laz_dir = SURVEY_DIR / "laz"
    found = sorted(laz_dir.glob(f"{tile}_*.laz"))
    if found:
        return found[0]
    z = zip_path(tile)
    if not z.exists():
        return None
    with zipfile.ZipFile(z) as zf:
        names = [m for m in zf.namelist() if m.lower().endswith(".laz")]
        if not names:
            raise SystemExit(f"{z}: no LAZ inside")
        laz_dir.mkdir(parents=True, exist_ok=True)
        zf.extract(names[0], laz_dir)
        return laz_dir / names[0]


def extent(region: Region, margin: float = MARGIN_M) -> tuple[float, float, float, float]:
    return region.min_e - margin, region.min_n - margin, region.max_e + margin, region.max_n + margin


def bin_points(x: np.ndarray, y: np.ndarray, cls: np.ndarray, west: float, south: float, east: float,
               north: float, res: float = RES_M, out: np.ndarray | None = None) -> np.ndarray:
    """Add points (BNG x, y and class) to the (bands, rows, cols) counts of the grid over (west .. north); rows run
    north to south. Points on or past the grid's edge are left out; counts stop at 255."""
    rows, cols = int(round((north - south) / res)), int(round((east - west) / res))
    if out is None:
        out = np.zeros((len(BANDS), rows, cols), np.uint8)
    col = np.floor((x - west) / res).astype(np.int64)
    row = np.floor((north - y) / res).astype(np.int64)
    ok = (col >= 0) & (col < cols) & (row >= 0) & (row < rows)
    for k, classes in enumerate(BANDS.values()):
        m = ok & np.isin(cls, classes)
        add = np.bincount(row[m] * cols + col[m], minlength=rows * cols).reshape(rows, cols)
        out[k] = np.minimum(out[k].astype(np.int64) + add, 255).astype(np.uint8)
    return out


def bin_tops(x: np.ndarray, y: np.ndarray, h: np.ndarray, returns: np.ndarray, west: float, south: float,
             east: float, north: float, res: float = RES_M, out: np.ndarray | None = None) -> np.ndarray:
    """Raise the (rows, cols) tops of the grid over (west .. north) to the points (BNG x, y; h, m above the DTM) of
    pulses that returned more than once (`returns`, the pulse's number of returns, > 1), in cm (uint16, 1..65535);
    0 where no such point stands above the DTM. Rows run north to south; points past the grid's edge are left out."""
    return _raise(x, y, h, np.asarray(returns) > 1, west, south, east, north, res, out)


def bin_vegetation(x: np.ndarray, y: np.ndarray, h: np.ndarray, cls: np.ndarray, west: float, south: float,
                   east: float, north: float, res: float = RES_M, out: np.ndarray | None = None) -> np.ndarray:
    """As bin_tops, for the points the survey classed as vegetation (`cls` in VEGETATION), whatever their pulse: per
    cell the highest vegetation return over the DTM, in cm (#158)."""
    return _raise(x, y, h, np.isin(cls, VEGETATION), west, south, east, north, res, out)


def _raise(x, y, h, keep, west, south, east, north, res, out) -> np.ndarray:
    """Raise the (rows, cols) uint16 grid over (west .. north) to the points `keep` picks that stand above the DTM
    (h, m), in cm (1..65535); rows run north to south, points past the grid's edge are left out."""
    rows, cols = int(round((north - south) / res)), int(round((east - west) / res))
    if out is None:
        out = np.zeros((rows, cols), np.uint16)
    col = np.floor((x - west) / res).astype(np.int64)
    row = np.floor((north - y) / res).astype(np.int64)
    cm = np.clip(np.round(np.asarray(h) * 100.0), 1, 65535).astype(np.int64)
    m = (col >= 0) & (col < cols) & (row >= 0) & (row < rows) & keep & (np.asarray(h) > 0)
    flat = out.reshape(-1)
    top = flat.astype(np.int64)
    np.maximum.at(top, row[m] * cols + col[m], cm[m])
    flat[:] = top.astype(np.uint16)
    return out


# What each tops raster holds: its band's name and the tag that says what a cell is.
TOPS = {
    "see_through": ("see_through_top_cm", "per cell, the highest return of a pulse with more than one return, in cm "
                                          "above the region's DTM (dtm_1m.tif); 0: none"),
    "vegetation": ("vegetation_top_cm", "per cell, the highest return classed as vegetation (classes 3, 4 and 5), in "
                                        "cm above the region's DTM (dtm_1m.tif); 0: none"),
}


def write_tops(tops: np.ndarray, west: float, north: float, out: Path, res: float = RES_M,
               kind: str = "see_through") -> None:
    import rasterio
    from rasterio.transform import from_origin
    name, band = TOPS[kind]
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out, "w", driver="GTiff", width=tops.shape[1], height=tops.shape[0], count=1,
                       dtype="uint16", crs="EPSG:27700", transform=from_origin(west, north, res, res),
                       compress="deflate", predictor=2, tiled=True, blockxsize=256, blockysize=256) as ds:
        ds.write(tops, 1)
        ds.descriptions = (name,)
        ds.update_tags(source="Environment Agency National LIDAR Programme point cloud 2020, flown 2020-01-20",
                       band=band)


def write(counts: np.ndarray, west: float, north: float, out: Path, res: float = RES_M) -> None:
    import rasterio
    from rasterio.transform import from_origin
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out, "w", driver="GTiff", width=counts.shape[2], height=counts.shape[1],
                       count=counts.shape[0], dtype="uint8", crs="EPSG:27700",
                       transform=from_origin(west, north, res, res), compress="deflate", predictor=2,
                       tiled=True, blockxsize=256, blockysize=256) as ds:
        ds.write(counts)
        ds.descriptions = tuple(BANDS)
        ds.update_tags(source="Environment Agency National LIDAR Programme point cloud 2020, flown 2020-01-20",
                       bands="points per cell: " + "; ".join(f"{k} = class {v}" for k, v in BANDS.items()))


def make(region: Region, lazs: list[Path], out: Path, tops_out: Path, dtm: Terrain, veg_out: Path) -> int:
    """Bin every point of `lazs` inside the region (+ margin) and write the three rasters (the tops' heights over
    `dtm`, the region's DTM); returns the points binned."""
    import laspy
    west, south, east, north = extent(region)
    counts, tops, veg, n = None, None, None, 0
    for laz in lazs:
        with laspy.open(laz) as reader:
            for pts in reader.chunk_iterator(CHUNK):
                x, y = np.asarray(pts.x), np.asarray(pts.y)
                m = (x >= west) & (x < east) & (y > south) & (y <= north)
                if m.any():
                    cls = np.asarray(pts.classification)[m]
                    counts = bin_points(x[m], y[m], cls, west, south, east, north, out=counts)
                    h = np.asarray(pts.z)[m] - dtm.sample(x[m], y[m])
                    tops = bin_tops(x[m], y[m], h, np.asarray(pts.number_of_returns)[m], west, south, east, north,
                                    out=tops)
                    veg = bin_vegetation(x[m], y[m], h, cls, west, south, east, north, out=veg)
                    n += int(m.sum())
    if counts is None:
        return 0
    write(counts, west, north, out)
    write_tops(tops, west, north, tops_out)
    write_tops(veg, west, north, veg_out, kind="vegetation")
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("regions", nargs="*")
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--out", type=Path, help="write DIR/<region>/<file>, not into data/cache")
    args = ap.parse_args()
    for rid in args.regions or sorted(p.stem for p in REGIONS_DIR.glob("*.json")):
        region = Region.load(rid)
        lazs = []
        for tile in tiles(region, MARGIN_M):
            if not zip_path(tile).exists() and laz_path(tile) is None and args.download:
                print(f"{rid}: downloading the {YEAR} point cloud for {tile} ...")
                aerial_photos.download(region, tile, PRODUCT, YEAR, zip_path(tile))
            laz = laz_path(tile)
            if laz is None:
                raise SystemExit(f"{rid}: no {YEAR} point cloud for {tile} ({zip_path(tile).name}; --download "
                                 f"fetches it)")
            lazs.append(laz)
        where = region.cache_dir if args.out is None else args.out / rid
        out, tops_out = where / sources.POINT_CLASSES_FILE, where / sources.POINT_TOPS_FILE
        veg_out = where / sources.VEG_TOPS_FILE
        dtm = Terrain.from_geotiff(region.cache_dir / "dtm_1m.tif")  # as the build reads it (sources.fetch_dtm)
        n = make(region, lazs, out, tops_out, dtm, veg_out)
        print(f"{rid}: {out} ({out.stat().st_size / 1e6:.1f} MB), {tops_out.name} "
              f"({tops_out.stat().st_size / 1e6:.1f} MB) and {veg_out.name} ({veg_out.stat().st_size / 1e6:.1f} MB), "
              f"{n:,} points, from {[p.name for p in lazs]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
