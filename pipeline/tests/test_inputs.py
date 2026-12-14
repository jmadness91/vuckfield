"""`build changed` (D108.2): a build records the inputs it read; a region is stale when any part differs.

Most tests run on a small world in a temporary folder (three regions: `a`, `b` touching it, `c` far away), and change
one input of each kind to see that exactly its part changes: a part that misses an input reads a stale build as
current, the failure that matters.
"""
import ast
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import regions
from vuckfield import align, build, ground, inputs, meshes, region, sources, world

PIPELINE = Path(__file__).resolve().parents[1]


def _definition(rid, e0, n0, size=500.0, **extra):
    return {"id": rid, "name": rid, "crs": "EPSG:27700",
            "bbox_bng": {"min_e": e0, "min_n": n0, "max_e": e0 + size, "max_n": n0 + size},
            "origin_bng": {"e": e0 + size / 2, "n": n0 + size / 2}, "terrain": {"mesh_spacing_m": 2.0},
            "landmarks": [], "acceptance": [], **extra}


ORIGIN = {"e": 500.0, "n": 250.0}


def _world(root: Path, ids: list[str], origin: dict = ORIGIN):
    (root / "world.json").write_text(json.dumps({"origin_bng": origin, "regions": ids}))


@pytest.fixture
def tw(tmp_path, monkeypatch):
    regs, cache, out, pipe = (tmp_path / n for n in ("regions", "cache", "build", "pipeline"))
    for d in (regs, out, pipe / "vuckfield"):
        d.mkdir(parents=True)
    defs = {"a": _definition("a", 0, 0), "b": _definition("b", 500, 0), "c": _definition("c", 5000, 0)}
    for rid, d in defs.items():
        (regs / f"{rid}.json").write_text(json.dumps(d))
    _world(tmp_path, ["a", "b", "c"])
    for d in ("a", "b", "c", "textures/ambientcg-Bricks085"):  # a pinned set (photos.SETS), a folder deeper
        (cache / d).mkdir(parents=True)
        (cache / d / "f.bin").write_bytes(b"one")
    (pipe / "vuckfield" / "build.py").write_text("x = 1\n")
    (pipe / "vuckfield" / "cli.py").write_text("y = 1\n")
    (pipe / "pyproject.toml").write_bytes((PIPELINE / "pyproject.toml").read_bytes())
    for mod, name, value in [(region, "REGIONS_DIR", regs), (region, "BUILD_DIR", out), (inputs, "REGIONS_DIR", regs),
                             (inputs, "CACHE_DIR", cache), (inputs, "PIPELINE", pipe),
                             (world, "WORLD_FILE", tmp_path / "world.json")]:
        monkeypatch.setattr(mod, name, value)
    monkeypatch.delenv("VUCKFIELD_PHOTOS", raising=False)
    return SimpleNamespace(root=tmp_path, regs=regs, cache=cache, out=out, pipe=pipe, defs=defs)


def _edit_definition(tw, rid, **change):
    (tw.regs / f"{rid}.json").write_text(json.dumps({**tw.defs[rid], **change}))


def _fetch(d: Path):
    d.mkdir(parents=True)
    (d / "f.bin").write_bytes(b"a candidate")


def _bump_mtime(p: Path):
    st = p.stat()
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000_000))


CHANGES = {  # name: (what to do, the parts that must change)
    "own code": (lambda tw, mp: (tw.pipe / "vuckfield" / "build.py").write_text("x = 2\n"), {"code"}),
    "a code file renamed": (lambda tw, mp: (tw.pipe / "vuckfield" / "build.py").rename(
        tw.pipe / "vuckfield" / "builds.py"), {"code"}),
    "the command line (not read by a build)": (lambda tw, mp: (tw.pipe / "vuckfield" / "cli.py").write_text("y = 2\n"),
                                               set()),
    "a comment in the code": (lambda tw, mp: (tw.pipe / "vuckfield" / "build.py").write_text("x = 1  # why\n"), set()),
    "a docstring in the code": (lambda tw, mp: (tw.pipe / "vuckfield" / "build.py").write_text(
        '"""What this module does."""\nx = 1\n'), set()),
    "own definition": (lambda tw, mp: _edit_definition(tw, "a", acceptance=["a new criterion"]), {"region"}),
    "a close neighbour's definition": (lambda tw, mp: _edit_definition(tw, "b", name="B"), {"neighbours"}),
    "a far region's name": (lambda tw, mp: _edit_definition(tw, "c", name="C"), set()),
    "a far region's floor lines": (lambda tw, mp: _edit_definition(tw, "c", road_floors=[
        {"road": "r", "ways": [1], "floor": [[5100, 100], [5200, 100]], "floor_width_m": 6.0}]),
                                   {"neighbours"}),
    "leaving the world": (lambda tw, mp: _world(tw.root, ["b", "c"]),
                          {"neighbours", "data"}),  # data: no neighbour's cache read any more
    "the world's origin moved": (lambda tw, mp: _world(tw.root, ["a", "b", "c"], {"e": 500.0, "n": 251.0}),
                                 {"neighbours"}),  # the water's ripples run from it (#156)
    "own data replaced": (lambda tw, mp: (tw.cache / "a" / "f.bin").write_bytes(b"two!"), {"data"}),
    "own data touched only": (lambda tw, mp: _bump_mtime(tw.cache / "a" / "f.bin"), {"data"}),
    "own data added": (lambda tw, mp: (tw.cache / "a" / "g.bin").write_bytes(b"new"), {"data"}),
    "a part download (ignored)": (lambda tw, mp: (tw.cache / "a" / "g.bin.part").write_bytes(b"x"), set()),
    "a close neighbour's data": (lambda tw, mp: (tw.cache / "b" / "f.bin").write_bytes(b"two!"), {"data"}),
    "a far region's data": (lambda tw, mp: (tw.cache / "c" / "f.bin").write_bytes(b"two!"), set()),
    "a pinned texture set": (lambda tw, mp: (tw.cache / "textures" / "ambientcg-Bricks085" / "f.bin").write_bytes(
        b"two!"), {"data"}),
    "a candidate set fetched, not pinned": (lambda tw, mp: _fetch(tw.cache / "textures" / "ambientcg-Asphalt999"),
                                            set()),  # #127: candidates in the shared cache rebuilt every region
    "photos off": (lambda tw, mp: mp.setenv("VUCKFIELD_PHOTOS", "0"), {"env"}),
    "a dependency's version": (lambda tw, mp: mp.setattr(inputs.importlib.metadata, "version", lambda n: "0.0"),
                               {"packages"}),
}


@pytest.mark.parametrize("change", list(CHANGES))
def test_each_input_changes_its_own_part_and_no_other(tw, monkeypatch, change):
    before = inputs.parts("a")
    act, expect = CHANGES[change]
    act(tw, monkeypatch)
    after = inputs.parts("a")
    assert {p for p in inputs.PARTS if before[p] != after[p]} == expect


def test_a_lone_region_leaving_the_world_changes_its_neighbours_part(tw):
    """Its ground fades to the countryside at the world's outer edge (ground.py), so membership alone is an input,
    even with no neighbour within reach (review of #108)."""
    before = inputs.parts("c")  # c: no region within reach
    assert inputs.near("c")[0] == []
    _world(tw.root, ["a", "b"])
    after = inputs.parts("c")
    assert {p for p in inputs.PARTS if before[p] != after[p]} == {"neighbours"}


def test_a_neighbour_exactly_at_the_reach_is_close(tw):
    (tw.regs / "d.json").write_text(json.dumps(_definition("d", 0, 500 + inputs.REACH_M)))
    _world(tw.root, ["a", "b", "c", "d"])
    close, far = inputs.near("a")
    assert sorted(close) == ["b", "d"] and far == ["c"]


def test_the_reach_covers_every_reach_a_build_reads_a_neighbour_at():
    assert inputs.REACH_M >= max(2 * align.BLEND_M, ground.MARGIN_M, meshes.REACH_BEYOND_M, sources.DTM_MARGIN_M)


def test_every_environment_variable_the_pipeline_reads_is_recorded_or_cannot_change_a_build():
    """Every VUCKFIELD_* name quoted anywhere in the pipeline, however it is read (get, getenv, [], `in`)."""
    read = set()
    for f in (PIPELINE / "vuckfield").glob("*.py"):
        if f.name != "inputs.py":
            read |= set(re.findall(r"""["'](VUCKFIELD_\w+)["']""", f.read_text(encoding="utf-8")))
    assert "VUCKFIELD_PHOTOS" in read  # the scan sees the one read we know of
    assert read - set(inputs.ENV) <= {"VUCKFIELD_OFFLINE"}  # whether to fetch: the data part sees what is there


def test_a_region_not_built_or_built_before_the_record_is_stale(tw):
    assert inputs.stale("a") == ["not built"]
    (tw.out / "a").mkdir()
    (tw.out / "a" / "manifest.json").write_text("{}")
    assert inputs.stale("a")[0].startswith("no inputs.json")


def test_a_build_is_current_until_one_part_changes_and_says_which(tw):
    (tw.out / "a").mkdir()
    (tw.out / "a" / "manifest.json").write_text("{}")
    inputs.record(tw.out / "a", inputs.snapshot("a"), "a", 12.3)
    rec = json.loads((tw.out / "a" / inputs.FILE).read_text())
    assert set(rec["parts"]) == set(inputs.PARTS) and rec["seconds"] == 12
    assert inputs.stale("a") == []
    now = inputs.parts("a")
    for part in inputs.PARTS:
        assert inputs.stale("a", {**now, part: "other"}) == [part]
    del rec["parts"]["env"]  # a record made before a part existed
    (tw.out / "a" / inputs.FILE).write_text(json.dumps(rec))
    assert inputs.stale("a") == ["env"]


def test_the_record_keeps_the_data_as_found_plus_what_the_build_downloaded(tw):
    """A file another process replaces during the build was not what the build read: the next `build changed` must
    rebuild. A file the build downloaded itself (absent at the start) was read: it must not."""
    (tw.out / "a").mkdir()
    (tw.out / "a" / "manifest.json").write_text("{}")
    snap = inputs.snapshot("a")
    (tw.cache / "a" / "downloaded.tif").write_bytes(b"fetched by the build")
    inputs.record(tw.out / "a", snap, "a", 1)
    assert inputs.stale("a") == []
    snap = inputs.snapshot("a")
    (tw.cache / "b" / "f.bin").write_bytes(b"replaced meanwhile")
    inputs.record(tw.out / "a", snap, "a", 1)
    assert inputs.stale("a") == ["data"]


def test_code_counts_what_python_runs_not_its_comments_or_docstrings(tmp_path):
    f = tmp_path / "m.py"

    def code(text: str) -> bytes:
        f.write_text(text)
        return inputs._code(f)
    base = code("def f(a):\n    return a + 1\n\n\nclass C:\n    k = 2\n")
    assert code('"""Module."""\n# a note\ndef f(a):\n    """Adds one."""\n    return a + 1  # one\n\n\n'
                'class C:\n    """A class."""\n    k = 2\n') == base
    assert code("def f(a):\n    return a + 2\n\n\nclass C:\n    k = 2\n") != base  # a constant
    assert code("def f(b):\n    return b + 1\n\n\nclass C:\n    k = 2\n") != base  # a name
    assert code('def f(a):\n    return "doc" + a\n\n\nclass C:\n    k = 2\n') != base  # a string that is not a docstring
    assert code('def f(a):\n    """Only a docstring."""\n') == code("def f(a):\n    pass\n")
    # only a bare string statement is a docstring: a first statement that assigns or returns a string is code
    for one, other in [('class C:\n    k = "a"\n', 'class C:\n    k = "b"\n'),
                       ('def f():\n    return "x"\n', 'def f():\n    return "y"\n'),
                       ('MODE = "fast"\nx = 1\n', 'MODE = "slow"\nx = 1\n')]:
        assert code(one) != code(other), one
    # methods' and async functions' docstrings too; an empty module hashes
    assert code('class C:\n    def m(self):\n        """Doc."""\n        return 1\n') == code(
        "class C:\n    def m(self):\n        return 1\n")
    assert code('async def g():\n    """Doc."""\n    return 1\n') == code("async def g():\n    return 1\n")
    assert code("") == code("# only a comment\n")
    broken = "def f(:\n"
    assert code(broken) == broken.encode()  # does not parse: its bytes
    g = tmp_path / "d.toml"
    g.write_bytes(b"a = 1  # comment\r\n")
    assert inputs._code(g) == b"a = 1  # comment\n"  # not Python: bytes, comments and all


def test_no_build_code_reads_its_docstrings_or_line_numbers():
    """The code part ignores docstrings and positions (D108.7): that holds only while no build reads them."""
    found = []
    for f in (PIPELINE / "vuckfield").glob("*.py"):
        if f.name not in inputs.NOT_READ:
            for word in re.findall(r"__doc__|\binspect\b|lineno|linecache|__code__|\btraceback\b", f.read_text(
                    encoding="utf-8")):
                found.append(f"{f.name}: {word}")
    assert found == []


def test_code_reads_the_same_from_a_crlf_checkout(tmp_path, monkeypatch):
    monkeypatch.setattr(inputs, "PIPELINE", tmp_path)
    (tmp_path / "a.py").write_bytes(b"x = 1\r\ny = 2\r\n")
    crlf = inputs._tree([tmp_path / "a.py"])
    (tmp_path / "a.py").write_bytes(b"x = 1\ny = 2\n")
    assert inputs._tree([tmp_path / "a.py"]) == crlf
    (tmp_path / "a.py").write_bytes(b"x = 1\ny = 3\n")
    assert inputs._tree([tmp_path / "a.py"]) != crlf


def test_packages_are_the_declared_dependencies_only():
    """Lanes' venvs differ in tools (laspy, pip): a build copied from another lane must not read as stale for that."""
    names = [p.split("==")[0] for p in inputs.packages()]
    block = (PIPELINE / "pyproject.toml").read_text(encoding="utf-8").split("dependencies = [", 1)[1].split("]", 1)[0]
    declared = {re.match(r"[A-Za-z0-9_.-]+", d).group().lower() for d in re.findall(r'"([^"]+)"', block)}
    assert set(names) == declared and "pillow" in declared
    assert not {"pip", "laspy", "pytest"} & set(names)
    assert all(not p.endswith("==missing") for p in inputs.packages())


def _assigned_names(node) -> set[str]:
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AugAssign, ast.AnnAssign, ast.NamedExpr)):
        targets = [node.target]
    else:
        return set()
    out = set()
    for t in targets:
        out |= {ast.unparse(e) for e in (t.elts if isinstance(t, ast.Tuple) else [t])}
    return out


def test_build_records_the_snapshot_it_took_before_reading_anything():
    """build.build takes `inputs.snapshot(region_id)` first and passes that same snapshot to `inputs.record`."""
    fn = next(n for n in ast.parse(Path(build.__file__).read_text()).body
              if isinstance(n, ast.FunctionDef) and n.name == "build")
    first = fn.body[0]
    assert isinstance(first, ast.Assign) and "inputs.snapshot(region_id)" in ast.unparse(first.value)
    target = first.targets[0]
    snap = ast.unparse(target.elts[-1] if isinstance(target, ast.Tuple) else target)
    assigned = [n for n in ast.walk(fn) if snap in _assigned_names(n)]
    assert assigned == [first]  # taken once, before anything is read: not again at the end
    snapshots = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and ast.unparse(n.func) == "inputs.snapshot"]
    assert len(snapshots) == 1
    calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and ast.unparse(n.func) == "inputs.record"]
    # into the folder this build writes (a scratch build's out_dir must not stamp the real build as current)
    assert len(calls) == 1 and ast.unparse(calls[0].args[0]) == "out" and ast.unparse(calls[0].args[1]) == snap
    outs = [n for n in fn.body if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == "out"]
    assert len(outs) == 1 and ast.unparse(outs[0].value) == "out_dir or region.build_dir"
    # and its old record goes before it reads or writes anything else (#130): a build cut short vouches for nothing
    lines = [ast.unparse(n) for n in fn.body]
    drop = next(i for i, s in enumerate(lines) if s == "(out / inputs.FILE).unlink(missing_ok=True)")
    first_read = next(i for i, s in enumerate(lines) if "sources.fetch" in s or "osm.read" in s)
    assert lines.index(ast.unparse(outs[0])) < drop < first_read


def test_with_building_off_a_stale_region_is_skipped(monkeypatch, tmp_path):
    monkeypatch.setattr(regions, "STALE", {})
    monkeypatch.setattr(regions, "path", lambda rid: tmp_path / rid)
    (tmp_path / "nursery-lane").mkdir()
    (tmp_path / "nursery-lane" / "manifest.json").write_text("{}")
    assert regions.built("nursery-lane")
    monkeypatch.setattr(inputs, "stale", lambda rid: ["code"] if rid == "nursery-lane" else [])
    regions.mark_stale()
    assert regions.STALE == {"nursery-lane": "code"} and not regions.built("nursery-lane")


# --- build changed (cli.build_changed) -------------------------------------------------------------------------------

def _fake_builds(monkeypatch, tw, stale, seconds, fail=()):
    """build_changed with the builds faked: which subprocesses ran, in order, and whether the world was rejoined."""
    import subprocess

    from vuckfield import cli
    monkeypatch.setattr(cli, "REGIONS_DIR", tw.regs)
    monkeypatch.setattr(inputs, "stale", lambda rid: stale.get(rid, []))
    monkeypatch.setattr(inputs, "recorded", lambda rid: {"seconds": seconds[rid]} if rid in seconds else None)
    ran = SimpleNamespace(calls=[], rejoined=0)

    def run(args, **kw):
        ran.calls.append("align" if "-c" in args else (args[-1], getattr(kw.get("stdout"), "name", "")))
        return SimpleNamespace(returncode=1 if args[-1] in fail else 0)
    monkeypatch.setattr(subprocess, "run", run)

    def rejoin():
        ran.rejoined += 1
        return 0
    monkeypatch.setattr(cli, "rejoin", rejoin)
    return cli, ran


def test_build_changed_settles_shifts_then_builds_only_the_stale_longest_first(tw, monkeypatch):
    (tw.regs / "c.json").write_text(json.dumps(_definition("c", 5000, 0, size=1000.0)))  # 4x a's area, never built
    cli, ran = _fake_builds(monkeypatch, tw, {"a": ["code"], "c": ["not built"]}, {"a": 100, "b": 50})
    assert cli.build_changed(jobs=1, dry_run=False) == 0
    assert ran.calls[0] == "align" and [c[0] for c in ran.calls[1:]] == ["c", "a"]  # c guessed at 4 x 100 s
    assert ran.rejoined == 1


def test_build_changed_with_nothing_stale_builds_nothing_and_rejoins_the_world(tw, monkeypatch):
    cli, ran = _fake_builds(monkeypatch, tw, {}, {"a": 100})
    assert cli.build_changed(jobs=3, dry_run=False) == 0
    assert ran.calls == [] and ran.rejoined == 1


def test_build_changed_dry_run_runs_nothing(tw, monkeypatch):
    cli, ran = _fake_builds(monkeypatch, tw, {"a": ["code"]}, {})
    assert cli.build_changed(jobs=3, dry_run=True) == 0
    assert ran.calls == [] and ran.rejoined == 0


def test_build_changed_retries_a_failed_build_alone_and_fails_without_rejoining(tw, monkeypatch):
    cli, ran = _fake_builds(monkeypatch, tw, {"a": ["code"], "b": ["data"]}, {"a": 10, "b": 20}, fail={"a"})
    assert cli.build_changed(jobs=2, dry_run=False) == 1
    builds = [c for c in ran.calls if c != "align"]
    assert sorted(c[0] for c in builds) == ["a", "a", "b"]
    assert builds[-1][0] == "a" and builds[-1][1].endswith("a.retry.log")  # the first log is kept
    assert ran.rejoined == 0


def test_a_never_built_region_is_expected_to_take_its_area_at_the_others_rate(tw):
    from vuckfield import cli
    assert cli.expected_seconds("a", {"a": 120}) == 120
    assert cli.expected_seconds("b", {"a": 120, "b": 0}) == pytest.approx(120)  # same area as a
    assert cli.expected_seconds("b", {}) > 0  # no records at all: its area, still ordered biggest first
