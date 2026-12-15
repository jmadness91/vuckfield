"""Mutation check of tests: does each new test fail when the code it guards is broken? (reviewer step 3; lessons,
Promoted 3; D108.6). Stdlib only.

    python world-builder/mutate.py <spec.py> [--only NAME ...] [--work DIR]

The spec (any .py file, written with the Write tool) defines:
    TESTS = ["tests/test_inputs.py"]          # pytest arguments, relative to pipeline/
    MUTANTS = [                               # (name, path under pipeline/ or unreal/..., old text, new text)
        ("M1 stale ignores data", "vuckfield/inputs.py", 'PARTS = ("code", "data")', 'PARTS = ("code",)'),
        ("M2 combine drops items", "unreal/Scripts/check_plan.py", "sorted(items.items()):", "sorted(items.items())[:1]:"),
    ]
Each mutant replaces `old` (exactly once; CRLF and LF read alike) in a copy of this checkout (pipeline/ without its
venv, regions/, world.json, what check.py reads (world-builder/, CLAUDE.md, .claude/agents and skills, both .gitignore
files), and the Unreal side's code the ue tests load by path: unreal/Scripts, unreal/Content/Python, unreal/Config; never the
worktree), runs TESTS there with building and Blender off, and must make them fail. A path starting `unreal/` or
`world-builder/`, or `.gitignore`, is the copy's (the unreal lane staged unreal/ by hand twice, 2026-12-11); any other
is under pipeline/. The copy is no git checkout: check.py's git rules pass there unread, so test them on a repo of
their own.
A baseline run with no mutant must pass first. `--work DIR` may name an existing folder: the copy is refreshed in it.

The copy imports its own `vuckfield` (PYTHONPATH and cwd set to it), and its conftest asserts so: a lane's editable
install once took the copy's place and every mutant "survived" (lessons 2026-12-10, buildings). Real-data tests skip
in the copy (no build/): mutate them on captured inputs, or keep mutants' builds (lessons, buildings #81).

Exit 0: every mutant killed. 1: one survived or did not apply. 2: the baseline failed (fix the spec or the copy).
"""
from __future__ import annotations

import argparse
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = ('import pathlib as _p, vuckfield as _v  # mutate.py: the tests must import the mutated copy\n'
         'assert _p.Path(_v.__file__).resolve().is_relative_to(_p.Path(__file__).resolve().parents[1]), (\n'
         '    f"vuckfield imported from {_v.__file__}, not the copy")\n')


def python() -> str:
    for p in (ROOT / "pipeline" / ".venv" / "Scripts" / "python.exe", ROOT / "pipeline" / ".venv" / "bin" / "python"):
        if p.exists():
            return str(p)
    return sys.executable


UNREAL_CODE = ("unreal/Scripts", "unreal/Content/Python", "unreal/Config")  # Config: the contract reads its ini (D176.1)
ROOTED = ("unreal/", "world-builder/", ".gitignore")  # a mutant path starting so is the copy's, not under pipeline/


def make_copy(work: Path) -> Path:
    skip = shutil.ignore_patterns(".venv", "__pycache__", "*.egg-info", ".pytest_cache")
    shutil.copytree(ROOT / "pipeline", work / "pipeline", ignore=skip, dirs_exist_ok=True)
    for rel in ("regions", "world-builder", ".claude/agents", ".claude/skills", *UNREAL_CODE):  # check.py reads all
        if (ROOT / rel).exists():
            shutil.copytree(ROOT / rel, work / rel, ignore=skip, dirs_exist_ok=True)
    for f in ("world.json", "CLAUDE.md", ".gitignore", "unreal/.gitignore"):  # the ignores: check.py's D155.2 rule
        if (ROOT / f).exists():
            shutil.copy2(ROOT / f, work / f)
    conftest = work / "pipeline" / "tests" / "conftest.py"
    conftest.write_text(GUARD + (conftest.read_text(encoding="utf-8") if conftest.exists() else ""), encoding="utf-8")
    return work / "pipeline"


def run_tests(pipe: Path, tests: list[str]) -> tuple[bool, str]:
    env = dict(os.environ, VUCKFIELD_TEST_BUILD="0", VUCKFIELD_BLENDER=r"C:\nonexistent\blender.exe",
               PYTHONPATH=str(pipe))
    env.pop("VUCKFIELD_PHOTOS", None)
    r = subprocess.run([python(), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *tests], cwd=pipe, env=env,
                       capture_output=True, text=True)
    lines = [line for line in r.stdout.splitlines() if line.strip()]
    return r.returncode == 0, (lines[-1] if lines else r.stderr.strip()[-200:])


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="mutate", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--only", nargs="*", default=[], help="mutant names (or their first word) to run")
    ap.add_argument("--work", help="the copy's folder (default: a new temporary one, removed afterwards)")
    args = ap.parse_args(argv)
    spec = runpy.run_path(args.spec)
    tests, mutants = list(spec["TESTS"]), list(spec["MUTANTS"])
    if args.only:
        mutants = [m for m in mutants if m[0] in args.only or m[0].split()[0] in args.only]
    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="mutate-"))
    try:
        pipe = make_copy(work)
        t0 = time.time()
        ok, last = run_tests(pipe, tests)
        print(f"{'BASELINE (no mutant)':48} {'passes' if ok else 'FAILS'}   {last}", flush=True)
        if not ok:
            print("mutate: the unmutated copy fails its tests; nothing a mutant does can be read from it")
            return 2
        results = []
        for name, rel, old, new in mutants:
            f = (work / rel) if rel.replace("\\", "/").startswith(ROOTED) else (pipe / rel)
            original = f.read_bytes()
            text = original.decode("utf-8").replace("\r\n", "\n")
            o, n = old.replace("\r\n", "\n"), new.replace("\r\n", "\n")
            if text.count(o) != 1:
                verdict, last = f"NOT APPLIED ({text.count(o)} matches)", ""
            else:
                f.write_bytes(text.replace(o, n).encode("utf-8"))
                try:
                    ok, last = run_tests(pipe, tests)
                finally:
                    f.write_bytes(original)
                verdict = "SURVIVED" if ok else "killed"
            results.append((name, verdict))
            print(f"{name:48} {verdict:9} {last}", flush=True)
        killed = sum(v == "killed" for _, v in results)
        print(f"\n{killed} of {len(results)} mutants killed in {(time.time() - t0) / 60:.1f} min "
              f"(tests: {' '.join(tests)})")
        return 0 if killed == len(results) else 1
    finally:
        if not args.work:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
