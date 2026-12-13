"""Which built regions the real-data tests can use. Built outputs are local (D17)."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
UNAVAILABLE: dict[str, str] = {}  # filled by conftest when a build fails
STALE: dict[str, str] = {}  # with VUCKFIELD_TEST_BUILD=0, regions built from other inputs (D108.2): skipped
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def path(region_id: str) -> Path:
    return ROOT / "build" / "regions" / region_id


def built(region_id: str) -> bool:
    return region_id not in STALE and (path(region_id) / "manifest.json").exists()


def stale_regions() -> dict[str, str]:
    """Built regions whose build differs from what their inputs make now, and why (vuckfield/inputs.py)."""
    from vuckfield import inputs
    from vuckfield.region import REGIONS_DIR
    out = {}
    for p in sorted(REGIONS_DIR.glob("*.json")):
        if (path(p.stem) / "manifest.json").exists():
            why = inputs.stale(p.stem)
            if why:
                out[p.stem] = ", ".join(why)
    return out


def mark_stale() -> None:
    """With building off (VUCKFIELD_TEST_BUILD=0): every test that asks `built()` skips a stale region."""
    STALE.update(stale_regions())


def manifest(region_id: str) -> dict:
    return json.loads((path(region_id) / "manifest.json").read_text())


def water_vertices(region_id: str):
    """A built region's water.glb read from the glb itself (trimesh drops COLOR_0 beside a material): east, north,
    height (BNG metres) and COLOR_0 (k, 4) uint8 of every vertex, and the faces (f, 3) into them; None when it has
    no water."""
    import struct

    import numpy as np
    m = manifest(region_id)
    if "water" not in m["files"]:
        return None
    data = (path(region_id) / m["files"]["water"]["file"]).read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc, blob = json.loads(data[20:20 + jl]), data[20 + jl + 8:]

    def acc(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        dt = {5126: np.float32, 5121: np.uint8, 5123: np.uint16, 5125: np.uint32}[a["componentType"]]
        k = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        assert v.get("byteStride", k * np.dtype(dt).itemsize) == k * np.dtype(dt).itemsize
        return np.frombuffer(blob, dt, a["count"] * k, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k)
    assert all("matrix" not in n and "translation" not in n for n in doc.get("nodes", []))  # positions as stored
    prims = [p for mesh in doc["meshes"] for p in mesh["primitives"]]
    vs, cs, fs, base = [], [], [], 0
    for p in prims:
        at = p["attributes"]
        v = acc(at["POSITION"]).astype(float)
        vs.append(v)
        cs.append(acc(at["COLOR_0"]) if "COLOR_0" in at else np.full((len(v), 4), 255, np.uint8))
        fs.append(acc(p["indices"]).reshape(-1, 3).astype(np.int64) + base)
        base += len(v)
    v, c, f = np.vstack(vs), np.vstack(cs), np.vstack(fs)
    o = m["coordinates"]["origin_bng"]
    return v[:, 0] + o["e"], -v[:, 2] + o["n"], v[:, 1], c, f


def needs(*region_ids: str):
    """Skip a real-data test when its region is not built, saying why."""
    missing = [r for r in region_ids if not built(r)]
    reason = "; ".join(f"{r} built from other inputs ({STALE[r]}): python -m vuckfield build changed" if r in STALE
                       else f"{r} not built ({UNAVAILABLE.get(r, 'run: python -m vuckfield build all')})"
                       for r in missing)
    return pytest.mark.skipif(bool(missing), reason=reason)


def fixture_manifest(region_id: str) -> dict:
    """A committed copy of a region's manifest for unit tests that need its shape, not its data."""
    return json.loads((FIXTURES / f"{region_id}.manifest.json").read_text())
