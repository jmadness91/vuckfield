"""Which built regions the real-data tests can use. Built outputs are local (D17)."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
UNAVAILABLE: dict[str, str] = {}  # filled by conftest when a build fails
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def path(region_id: str) -> Path:
    return ROOT / "build" / "regions" / region_id


def built(region_id: str) -> bool:
    return (path(region_id) / "manifest.json").exists()


def manifest(region_id: str) -> dict:
    return json.loads((path(region_id) / "manifest.json").read_text())


def needs(*region_ids: str):
    """Skip a real-data test when its region is not built, saying why."""
    missing = [r for r in region_ids if not built(r)]
    reason = "; ".join(f"{r} not built ({UNAVAILABLE.get(r, 'run: python -m vuckfield build all')})" for r in missing)
    return pytest.mark.skipif(bool(missing), reason=reason)


def fixture_manifest(region_id: str) -> dict:
    """A committed copy of a region's manifest for unit tests that need its shape, not its data."""
    return json.loads((FIXTURES / f"{region_id}.manifest.json").read_text())
