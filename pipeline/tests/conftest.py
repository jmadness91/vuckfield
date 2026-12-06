"""Build outputs are not committed (D17): build any region that is missing before tests read it.

The first run downloads OSM and LIDAR into data/cache/ (CI caches that folder); later runs reuse it.
"""
from vuckfield.build import build
from vuckfield.region import BUILD_DIR, REGIONS_DIR


def pytest_sessionstart(session):
    for path in sorted(REGIONS_DIR.glob("*.json")):
        if not (BUILD_DIR / path.stem / "manifest.json").exists():
            build(path.stem)
