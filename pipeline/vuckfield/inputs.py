"""What a region's build read, fingerprinted part by part, so `build changed` rebuilds only the regions whose inputs
changed since they were built (D108.2), and the real-data tests can tell a build made from other inputs.

A build records its parts in build/regions/<id>/inputs.json. The parts:
- code: every file under pipeline/vuckfield (but NOT_READ) and pipeline/pyproject.toml, as they stand (uncommitted
  edits too); a Python module by its syntax tree, so comments and docstrings do not count (D108.7);
- packages: the versions of the pipeline's declared dependencies (pyproject.toml);
- env: the environment variables a build's output depends on (ENV);
- region: the region's own definition (regions/<id>.json);
- neighbours: whether it is in the world, the definitions of the world's regions within REACH_M of it (their boxes
  shape its OSM shift, seams, ground and apron), every other region's road floor lines (D77: a kept line may
  reach into any region), and the world's origin (world.json's origin_bng: the water's ripples run from it, #156);
- data: the files in data/cache for it, those neighbours and the shared textures (name, size, time), as the build
  found them when it started, plus any it downloaded itself.
Anything else a build reads (build/ itself: alignment caches; build/textures, the texture maps made once, #125, filed
under a key of the code and data they are made from) is derived from these.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.metadata
import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from . import world
from .region import CACHE_DIR, REGIONS_DIR, Region

PIPELINE = Path(__file__).resolve().parents[1]
FILE = "inputs.json"
# Past every reach at which a build reads a neighbour: the shift field (2 x align.BLEND_M = 100 m), the ground's
# land-cover raster (ground.MARGIN_M = 96 m), the DTM's margin (64 m) and the apron (meshes.REACH_BEYOND_M = 60 m).
# A test holds it above each of them.
REACH_M = 250.0
PARTS = ("code", "packages", "env", "region", "neighbours", "data")
NOT_READ = {"cli.py", "__main__.py", "inputs.py"}  # the command line and this bookkeeping: no build reads them
# Environment variables that change what a build draws, with their defaults. VUCKFIELD_OFFLINE only decides whether
# missing data is fetched (the data part sees what was there). A test fails on any other read of the environment.
ENV = {"VUCKFIELD_PHOTOS": "1"}


def _digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16]


def _code(f: Path) -> bytes:
    """What a file contributes to the code part. A Python module: its syntax tree without docstrings, so an edit to a
    comment or a docstring rebuilds nothing (#107 rebuilt every region four times for review notes, many of them
    words; D108.7). Anything else, or a module that does not parse: its bytes (CRLF read as LF)."""
    raw = f.read_bytes().replace(b"\r\n", b"\n")
    if f.suffix != ".py":
        return raw
    key = hashlib.sha256(raw).digest()  # parsing is ~50x slower than hashing: once per text per process
    if key not in _CODE:
        _CODE[key] = _syntax(raw)
    return _CODE[key]


_CODE: dict[bytes, bytes] = {}


def _syntax(raw: bytes) -> bytes:
    try:
        tree = ast.parse(raw)
    except (SyntaxError, ValueError):
        return raw
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and body
                and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            node.body = body[1:] or [ast.Pass()]
    return ast.dump(tree, include_attributes=False).encode()


def _tree(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for root in paths:
        files = sorted(root.rglob("*")) if root.is_dir() else [root]
        for f in files:
            if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc" and f.name not in NOT_READ:
                h.update(f.relative_to(PIPELINE).as_posix().encode() + b"\0")
                h.update(_code(f) + b"\0")
    return h.hexdigest()[:16]


def listing(region_id: str) -> dict[str, str]:
    """name -> size:mtime of the cache files a build of the region may read: its own, its neighbours', the textures'."""
    from . import photos  # the pinned sets: a candidate fetched into the shared cache is read by no build (#127)
    close, _ = near(region_id)
    out = {}
    sets = [CACHE_DIR / "textures" / s for s in sorted(photos.SETS)]
    for d in [CACHE_DIR / region_id, *(CACHE_DIR / r for r in close), *sets]:
        for root, _, names in os.walk(d):
            for n in names:
                if not n.endswith(".part"):
                    st = os.stat(os.path.join(root, n))
                    out[os.path.relpath(os.path.join(root, n), CACHE_DIR).replace(os.sep, "/")] = \
                        f"{st.st_size}:{st.st_mtime_ns}"
    return out


def _gap(a: Region, b: Region) -> float:
    return math.hypot(max(a.min_e - b.max_e, b.min_e - a.max_e, 0.0), max(a.min_n - b.max_n, b.min_n - a.max_n, 0.0))


def _definition(region_id: str) -> dict:
    return json.loads((REGIONS_DIR / f"{region_id}.json").read_text(encoding="utf-8"))


def _world_ids() -> list[str]:
    return world.load_definition(world.WORLD_FILE)["regions"] if world.WORLD_FILE.exists() else []


def _world_origin() -> dict | None:
    """world.json's origin_bng: the water's ripples run from it (water.flow_uv, #156)."""
    return world.load_definition(world.WORLD_FILE).get("origin_bng") if world.WORLD_FILE.exists() else None


def near(region_id: str) -> tuple[list[str], list[str]]:
    """(the world's regions within REACH_M of this one, the world's other regions)."""
    ids = _world_ids()
    if region_id not in ids:
        return [], []
    me = Region.load(region_id)
    others = [Region.load(r) for r in ids if r != region_id]
    return [r.id for r in others if _gap(me, r) <= REACH_M], [r.id for r in others if _gap(me, r) > REACH_M]


def packages() -> list[str]:
    """The versions of the pipeline's declared dependencies (pyproject.toml): what a build imports. Tools' extras
    (laspy for point classes, pip, git-filter-repo) differ between the lanes' venvs and change no build."""
    import tomllib
    deps = tomllib.loads((PIPELINE / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    names = [re.split(r"[<>=!~\[; ]", d, maxsplit=1)[0] for d in deps]
    out = []
    for n in sorted(names):
        try:
            out.append(f"{n.lower()}=={importlib.metadata.version(n)}")
        except importlib.metadata.PackageNotFoundError:
            out.append(f"{n.lower()}==missing")
    return out


def parts(region_id: str, files: dict[str, str] | None = None) -> dict[str, str]:
    close, far = near(region_id)
    floors = sorted(json.dumps(f, sort_keys=True) for r in far for f in _definition(r).get("road_floors", []))
    return {
        "code": _tree([PIPELINE / "vuckfield", PIPELINE / "pyproject.toml"]),
        "packages": _digest(packages()),
        "env": _digest({k: os.environ.get(k, default) for k, default in ENV.items()}),
        "region": _digest(_definition(region_id)),
        "neighbours": _digest({"in_world": region_id in _world_ids(), "near": {r: _definition(r) for r in close},
                               "floors": floors, "origin": _world_origin()}),
        "data": _digest(listing(region_id) if files is None else files),
    }


def snapshot(region_id: str) -> dict:
    """Taken by build() before it reads anything: the parts, and the cache files as they were."""
    files = listing(region_id)
    return {"parts": parts(region_id, files), "files": files}


def record(out: Path, snap: dict, region_id: str, seconds: float) -> None:
    """Called by build() once it has written the manifest. The data part is the cache as the build found it, plus the
    files that were absent then and present now (what it downloaded for itself or a neighbour). A file another
    process replaced meanwhile keeps its old entry, so the next `build changed` sees it changed."""
    files = dict(snap["files"])
    files.update({k: v for k, v in listing(region_id).items() if k not in snap["files"]})
    read = {**snap["parts"], "data": _digest(files)}
    (out / FILE).write_text(json.dumps({"parts": read, "made": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                        "seconds": round(seconds)}, indent=2) + "\n")


def recorded(region_id: str) -> dict | None:
    path = Region.load(region_id).build_dir / FILE
    return json.loads(path.read_text()) if path.exists() else None


def stale(region_id: str, now: dict[str, str] | None = None) -> list[str]:
    """Why the region's build is not what its inputs make now: [] when it is. A part the record lacks (an older
    record) counts as changed."""
    build_dir = Region.load(region_id).build_dir
    if not (build_dir / "manifest.json").exists():
        return ["not built"]
    rec = recorded(region_id)
    if rec is None:
        return ["no inputs.json (built before D108.2, or cut short)"]
    now = now or parts(region_id)
    return [p for p in PARTS if p not in rec.get("parts", {}) or rec["parts"][p] != now.get(p)]
