"""Build outputs are not committed (D17): build any region that is missing before tests read it.

The first run downloads OSM and LIDAR into data/cache/; later runs reuse it. If a region cannot be built
(e.g. CI, where the Environment Agency throttles GitHub's runners), tests that need it are skipped with the
reason (see regions.py); unit tests use committed fixtures and always run. VUCKFIELD_TEST_BUILD=0 turns building
off (docs-only pushes): then a region built from other inputs than these (D108.2) is skipped, not read as current.
With building on, such a region is read as built. Either way the stale regions are named at the end of the run:
`python -m vuckfield build changed` brings them up to date.
"""
import os

import pytest

import regions
from vuckfield import textures
from vuckfield.build import build
from vuckfield.region import BUILD_DIR, REGIONS_DIR

STALE_SEEN: dict[str, str] = {}


@pytest.fixture(autouse=True)
def _texture_maps_in_memory(monkeypatch):
    """Tests make texture maps in memory (#125): they swap sets and parameters the disk cache's key cannot see, and
    must never write into the checkout's build/textures."""
    monkeypatch.setattr(textures, "DISK_CACHE", None)


def pytest_sessionstart(session):
    if os.environ.get("VUCKFIELD_TEST_BUILD", "1") == "0":
        regions.mark_stale()
        return
    for path in sorted(REGIONS_DIR.glob("*.json")):
        if not (BUILD_DIR / path.stem / "manifest.json").exists():
            try:
                build(path.stem)
            except Exception as exc:  # noqa: BLE001 - recorded and reported as the skip reason
                regions.UNAVAILABLE[path.stem] = f"{type(exc).__name__}: {str(exc)[:160]}"
    STALE_SEEN.update(regions.stale_regions())


def pytest_terminal_summary(terminalreporter):
    """At the end, where `-q` still prints (a report header does not show under -q)."""
    stale = STALE_SEEN or regions.STALE
    if stale:
        terminalreporter.write_line(
            f"WARNING: real-data tests {'skipped' if regions.STALE else 'read'} builds made from other inputs: "
            f"{'; '.join(f'{r} ({why})' for r, why in stale.items())}. python -m vuckfield build changed",
            yellow=True)
