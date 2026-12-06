"""Build outputs are not committed (D17): build any region that is missing before tests read it.

The first run downloads OSM and LIDAR into data/cache/; later runs reuse it. If a region cannot be built
(e.g. CI, where the Environment Agency throttles GitHub's runners), tests that need it are skipped with the
reason (see regions.py); unit tests use committed fixtures and always run. VUCKFIELD_TEST_BUILD=0 turns
building off (CI already tried once).
"""
import os

import regions
from vuckfield.build import build
from vuckfield.region import BUILD_DIR, REGIONS_DIR


def pytest_sessionstart(session):
    if os.environ.get("VUCKFIELD_TEST_BUILD", "1") == "0":
        return
    for path in sorted(REGIONS_DIR.glob("*.json")):
        if not (BUILD_DIR / path.stem / "manifest.json").exists():
            try:
                build(path.stem)
            except Exception as exc:  # noqa: BLE001 - recorded and reported as the skip reason
                regions.UNAVAILABLE[path.stem] = f"{type(exc).__name__}: {str(exc)[:160]}"
