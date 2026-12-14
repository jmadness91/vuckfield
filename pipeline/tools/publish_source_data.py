"""Pack the downloaded source data (data/cache) and publish it as the `source-data` GitHub release, which CI
downloads to build every region without contacting OSM or the Environment Agency (EA throttles GitHub's
runners; D19). Optional files (the aerial photo crops, D35; the point classes, D44) go in where a region has
them. Run after adding a region or changing a region's bbox (and tools/aerial_photos.py first, where QGIS is
installed, and tools/point_classes.py):

    python tools/publish_source_data.py            # pack + upload (needs `gh`, logged in)
    python tools/publish_source_data.py --dry-run  # pack only; prints what would be published
"""
import argparse
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
from vuckfield.region import CACHE_DIR, REGIONS_DIR  # noqa: E402
from vuckfield.sources import CACHE_FILES, OPTIONAL_CACHE_FILES  # noqa: E402

TAG = "source-data"
TITLE = "Source data (OSM, EA LIDAR, EA aerial photo crops, EA point classes)"
ASSET = "source-data.tar.gz"
NOTICE = """Source data for the Vuckfield pipeline (raw downloads, unmodified, except the aerial photo crops and
the point classes).

OpenStreetMap extracts (map.osm): (c) OpenStreetMap contributors.
Available under the Open Database Licence 1.0 (https://opendatacommons.org/licenses/odbl/1-0/);
see https://www.openstreetmap.org/copyright.

Environment Agency LIDAR Composite DTM 1 m and DSM 1 m, first and last return (*.tif): Contains Environment
Agency information (c) Environment Agency and database right. Open Government Licence v3.0
(https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

Environment Agency Vertical Aerial Photography RGB 2009, 10 cm (aerial_rgb_2009.tif, where present): cropped to
the region and averaged to 25 cm. Contains Environment Agency information (c) Environment Agency and database
right. Open Government Licence v3.0.

Environment Agency National LIDAR Programme point cloud 2020 (point_classes_2020.tif, where present): points per
0.5 m cell by the survey's classification (building; ground and low vegetation; high vegetation;
unclassified); (point_tops_2020.tif, where present) per 0.5 m cell the highest return of a pulse with more than
one return, in cm above the DTM; and (veg_tops_2020.tif, where present) per 0.5 m cell the highest return classed
as vegetation, in cm above the DTM. Contains
Environment Agency information (c) Environment Agency and database right. Open Government Licence v3.0.
"""


def pack(out: Path, cache_dir: Path = CACHE_DIR, regions_dir: Path = REGIONS_DIR) -> dict:
    """Write the tarball (paths relative to the repo root: data/cache/<region>/<file>); return its index."""
    index = {"packed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "regions": {}}
    missing = []
    with tarfile.open(out, "w:gz") as tar:
        for region_file in sorted(regions_dir.glob("*.json")):
            rid = region_file.stem
            bbox = json.loads(region_file.read_text())["bbox_bng"]
            files = {}
            for name in CACHE_FILES + OPTIONAL_CACHE_FILES:
                src = cache_dir / rid / name
                if not src.exists():
                    if name in CACHE_FILES:
                        missing.append(f"{rid}/{name}")
                    continue
                files[name] = hashlib.sha256(src.read_bytes()).hexdigest()
                tar.add(src, arcname=f"data/cache/{rid}/{name}")
            index["regions"][rid] = {"bbox_bng": bbox, "sha256": files}
        if missing:
            raise SystemExit(f"not cached locally, build these regions first: {missing}")
        for name, text in (("SOURCE_DATA.json", json.dumps(index, indent=2)), ("NOTICE.txt", NOTICE)):
            data = text.encode()
            info = tarfile.TarInfo(f"data/cache/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return index


def publish(asset: Path, index: dict) -> None:
    notes = (f"Raw OSM and EA LIDAR downloads (and EA aerial photo crops and point classes) for regions {', '.join(index['regions'])}, packed "
             f"{index['packed_at']}. Used by CI (see .github/workflows/ci.yml); refreshed by "
             f"pipeline/tools/publish_source_data.py.\n\n" + NOTICE)
    exists = subprocess.run(["gh", "release", "view", TAG], cwd=ROOT, capture_output=True).returncode == 0
    if not exists:
        subprocess.run(["gh", "release", "create", TAG, str(asset), "--title", TITLE,
                        "--notes", notes, "--target", "main"], cwd=ROOT, check=True)
    else:
        subprocess.run(["gh", "release", "upload", TAG, str(asset), "--clobber"], cwd=ROOT, check=True)
        subprocess.run(["gh", "release", "edit", TAG, "--title", TITLE, "--notes", notes], cwd=ROOT, check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        asset = Path(tmp) / ASSET
        index = pack(asset)
        print(f"{ASSET}: {asset.stat().st_size / 1e6:.1f} MB, regions {list(index['regions'])}")
        if not args.dry_run:
            publish(asset, index)
            print(f"published to release '{TAG}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
