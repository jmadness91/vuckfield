"""The push queue for pipeline-changing pushes (D108.2). Stdlib only. Its state lives in the repository's common git
directory, which every lane's worktree on this PC shares (never in a working tree, never committed).

A push that changes what a build reads (PIPELINE_INPUTS) takes its turn, so no lane rebases onto another lane's
pipeline change while it is still building and testing its own:

    python world-builder/pushq.py needs                  does work not yet on origin/main change the pipeline's inputs?
                                                         exit 0 yes (queue), 1 no, 2 could not tell (git failed)
    python world-builder/pushq.py join <lane> "<what>"   queue up when the change is ready to push (again: updates <what>)
    python world-builder/pushq.py wait <lane> [--minutes 30]
                                                         exit 0 when it is your turn; 3 still waiting after the minutes
                                                         (call it again); 2 not in the queue
    then, holding the turn:
      git fetch && git rebase origin/main
      python world-builder/pushq.py turn <lane>          after each step: renews the turn; exit 4 if you lost it
      python -m vuckfield build changed; pytest; check.py
      python world-builder/pushq.py turn <lane> && git push origin HEAD:main
      (push rejected: fetch, rebase, build changed, test again, then turn and push)
    python world-builder/pushq.py done <lane>            leave the queue (pushed, or gave up): the next lane's turn
    python world-builder/pushq.py status                 who holds the turn, who waits, how long; and the Unreal check's
                                                         step, with what lanes may run beside it (D108.12)
    python world-builder/pushq.py check pipeline|unreal|end [--tier T --sha S --pid P]
                                                         build_headless.ps1 only: the check's step, for `status`

While a check's pipeline step runs (the editor shooting befores while the regions build), lanes do light work only.
Once its Unreal step starts (levels, shots, walks: mostly GPU), the push turn's holder may build at --jobs 2 and run
the full pytest beside it; every other lane stays at --jobs 1 (D108.12, a trial: kept if the next -Full's Unreal step
grows under 10 %; one lane, since two at --jobs 2 beside the editor held the CPU at 100 %, 2026-12-14). Never Blender
while the editor runs.

Docs-only pushes (lane files, STATE, decisions, lessons, cameras) never queue. A turn not renewed for HOLD_MAX_MIN is
dropped by the next `wait`, `turn` or `status` (its holder stopped without `done`), with a line saying so; the holder
finds out at its next `turn` (exit 4) and must not push. Join when ready to push, not before: in an Unreal check's
pipeline step builds and tests are held back, so wait for its Unreal step (`status`) before joining.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANES = ("town", "buildings", "textures", "unreal", "coordinator")
PIPELINE_INPUTS = ("pipeline/vuckfield/", "pipeline/pyproject.toml", "regions/", "world.json")
# Between renewals (`turn`): the longest single step is `build changed` of every region (10.3 min at 4 jobs on an
# idle PC, 15.6 at 3 beside the editor) or the full pytest (~9 min); 45 min leaves room for a slow one.
HOLD_MAX_MIN = 45
POLL_S = 10
LOCK_STALE_S = 30


class GitFailed(Exception):
    pass


def _git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        raise GitFailed(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def _common() -> Path:
    p = Path(_git("rev-parse", "--git-common-dir"))
    return p if p.is_absolute() else (ROOT / p).resolve()


class _Locked:
    """An exclusive lock file holding this holder's token. A lock older than LOCK_STALE_S (its holder died) is broken
    by renaming it to a name of the breaker's own, which only one breaker can do; release removes only our own."""

    def __init__(self, common: Path):
        self.path = common / "vuckfield-pushq.lock"
        self.token = uuid.uuid4().hex

    def __enter__(self):
        t0 = time.time()
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, self.token.encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > LOCK_STALE_S:
                        broken = self.path.with_name(f"{self.path.name}.broken-{self.token}")
                        os.rename(self.path, broken)  # atomic: a second breaker finds it gone and retries
                        broken.unlink(missing_ok=True)
                        continue
                except (FileNotFoundError, PermissionError):
                    continue
                if time.time() - t0 > 2 * LOCK_STALE_S:
                    raise SystemExit(f"pushq: {self.path} held for over {2 * LOCK_STALE_S} s")
                time.sleep(0.1)

    def __exit__(self, *exc):
        try:
            if self.path.read_text() == self.token:
                self.path.unlink()
        except FileNotFoundError:
            pass


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _age_min(stamp: str | None) -> float:
    return (datetime.now().astimezone() - datetime.fromisoformat(stamp)).total_seconds() / 60 if stamp else 0.0


def _state_file(common: Path) -> Path:
    return common / "vuckfield-pushq.json"


def _load(common: Path) -> dict:
    f = _state_file(common)
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"queue": []}


def _save(common: Path, state: dict) -> None:
    q = state["queue"]
    if q and not q[0].get("renewed"):
        q[0]["renewed"] = q[0]["turn_since"] = _now()  # the head's turn starts when it gets there
    tmp = _state_file(common).with_suffix(f".tmp-{uuid.uuid4().hex}")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, _state_file(common))  # never a half-written state


def _expire(state: dict) -> list[str]:
    said = []
    while state["queue"] and _age_min(state["queue"][0].get("renewed")) > HOLD_MAX_MIN:
        gone = state["queue"].pop(0)
        said.append(f"pushq: dropped {gone['lane']} ({gone['what']}): its turn was not renewed for {HOLD_MAX_MIN} min")
    return said


def describe(state: dict) -> str:
    if not state["queue"]:
        return "push queue: empty"
    lines = []
    for i, e in enumerate(state["queue"]):
        when = (f"turn for {_age_min(e.get('turn_since')):.0f} min (renewed {_age_min(e.get('renewed')):.0f} min ago)"
                if i == 0 else f"waiting {_age_min(e['joined']):.0f} min")
        lines.append(f"  {i + 1}. {e['lane']:11} {when:40} {e['what']}")
    return "push queue:\n" + "\n".join(lines)


def _check_file(common: Path) -> Path:
    return common / "vuckfield-check.json"


def unreal_running() -> bool | None:
    """An Unreal editor runs on this PC; None when it cannot be told (not Windows, tasklist failed)."""
    if os.name != "nt":
        return None
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq UnrealEditor.exe", "/NH"], capture_output=True,
                             text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return "UnrealEditor.exe" in out


def pid_alive(pid) -> bool | None:
    """The process runs; None when it cannot be told (no pid, not Windows, tasklist failed)."""
    if not pid or os.name != "nt":
        return None
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"], capture_output=True, text=True,
                             timeout=30).stdout
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return f" {int(pid)} " in out


# A recorded step older than this, with nothing to say its run is alive, ended without `check end`. The longest
# pipeline step seen was 14.2 min (all 11 regions); a -Full's Unreal step ~36-46 min.
STALE_MIN = {"pipeline": 60, "unreal": 120}


def describe_check(check: dict | None, editor: bool | None, alive: bool | None = None) -> str:
    """One line: the Unreal check's step and what lanes may run beside it (D108.12). `alive`: the recording
    run's own process (build_headless.ps1's $PID, `check --pid`) still runs. A run that is not streamed builds its
    pipeline step before the editor starts, so no editor in the pipeline step says nothing; the Unreal step always
    has one. A running editor always holds the PC: after go.json the editor runs on when its script dies. $PID is
    the PowerShell host's, which can outlive the run, so a step past STALE_MIN with no editor is stale even then."""
    if not check:
        if editor:
            return ("unreal: an editor runs with no check step recorded (an experiment, or a check from before "
                    "D108.12): light work only (build at --jobs 1, no full pytest, no Blender)")
        return "unreal: no check running"
    phase = check.get("phase")
    if editor is not True and (alive is False or (phase == "unreal" and editor is False)
                               or _age_min(check.get("since")) > STALE_MIN.get(phase, 60)):
        return (f"unreal: a check step was recorded ({phase}, since {check.get('since')}) but its run is gone: it "
                f"ended without `check end`; nothing held back")
    what = f"-{check.get('tier') or '?'} on {check.get('sha') or '?'}"
    since = f"{check.get('phase')} step for {_age_min(check.get('since')):.0f} min"
    if check.get("phase") == "unreal":
        return (f"unreal: check {what}, {since}: the push turn's holder may build at --jobs 2 and run the full "
                f"pytest (D108.12); every other lane builds at --jobs 1, targeted tests only; no Blender")
    return f"unreal: check {what}, {since}: light work only (build at --jobs 1, no full pytest, no Blender)"


def needs() -> list[str]:
    """Paths under the pipeline's inputs that differ from origin/main: committed since it, or uncommitted."""
    changed = _git("diff", "--name-only", "origin/main...HEAD").splitlines()
    changed += [line[3:] for line in _git("status", "--porcelain").splitlines()]
    return sorted({p for p in changed if p.startswith(PIPELINE_INPUTS)})


def _update(common: Path, change) -> tuple[dict, list[str], object]:
    with _Locked(common):
        state = _load(common)
        said = _expire(state)
        out = change(state)
        _save(common, state)
    return state, said, out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="pushq", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("join")
    j.add_argument("lane", choices=LANES)
    j.add_argument("what")
    w = sub.add_parser("wait")
    w.add_argument("lane", choices=LANES)
    w.add_argument("--minutes", type=float, default=30.0)
    for name in ("turn", "done"):
        sub.add_parser(name).add_argument("lane", choices=LANES)
    sub.add_parser("status")
    sub.add_parser("needs")
    c = sub.add_parser("check")
    c.add_argument("phase", choices=("pipeline", "unreal", "end"))
    c.add_argument("--tier")
    c.add_argument("--sha")
    c.add_argument("--pid", type=int, help="the check's own process ($PID in build_headless.ps1)")
    args = ap.parse_args(argv)

    try:
        if args.cmd == "needs":
            files = needs()
            print(("yes: queue this push (pushq.py join): " + ", ".join(files[:8]) + (" ..." if len(files) > 8 else ""))
                  if files else "no: nothing under the pipeline's inputs differs from origin/main; push without queueing")
            return 0 if files else 1
        common = _common()
    except GitFailed as e:
        print(f"pushq: could not tell ({e})")
        return 2

    def head(state: dict) -> str | None:
        return state["queue"][0]["lane"] if state["queue"] else None

    if args.cmd == "check":
        f = _check_file(common)
        if args.phase == "end":
            f.unlink(missing_ok=True)
            return 0
        old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        rec = {"phase": args.phase, "since": _now(), "tier": args.tier or old.get("tier"),
               "sha": args.sha or old.get("sha"), "pid": args.pid or old.get("pid")}
        tmp = f.with_suffix(f".tmp-{uuid.uuid4().hex}")
        tmp.write_text(json.dumps(rec), encoding="utf-8")
        os.replace(tmp, f)
        return 0
    if args.cmd == "status":
        state, said, _ = _update(common, lambda s: None)
        f = _check_file(common)
        check = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        alive = pid_alive(check.get("pid")) if check else None
        print("\n".join(said + [describe(state), describe_check(check, unreal_running(), alive)]))
        return 0
    if args.cmd == "join":
        def join(s):
            mine = [e for e in s["queue"] if e["lane"] == args.lane]
            if mine:
                mine[0]["what"] = args.what
            else:
                s["queue"].append({"lane": args.lane, "what": args.what, "joined": _now(), "turn_since": None,
                                   "renewed": None})
        state, said, _ = _update(common, join)
        print("\n".join(said + [describe(state)]))
        return 0
    if args.cmd == "turn":
        def renew(s):
            if head(s) == args.lane:
                s["queue"][0]["renewed"] = _now()
                return True
            return False
        state, said, held = _update(common, renew)
        for line in said:
            print(line)
        if held:
            print(f"pushq: {args.lane} holds the turn (renewed)")
            return 0
        print(f"pushq: {args.lane} does NOT hold the turn (dropped, or never had it). Do not push: join, wait, then "
              f"rebase, build changed and test again.\n{describe(state)}")
        return 4
    if args.cmd == "done":
        def leave(s):
            held = head(s) == args.lane
            s["queue"] = [e for e in s["queue"] if e["lane"] != args.lane]
            for e in s["queue"][:1]:
                if held:
                    e["renewed"] = e["turn_since"] = None  # the next lane's turn starts now (set by _save)
            return held
        state, said, held = _update(common, leave)
        print("\n".join(said + ([] if held else [f"pushq: {args.lane} did not hold the turn"]) + [describe(state)]))
        return 0
    # wait
    deadline = time.time() + args.minutes * 60
    while True:
        state, said, _ = _update(common, lambda s: None)
        for line in said:
            print(line)
        lanes = [e["lane"] for e in state["queue"]]
        if args.lane not in lanes:
            print(f"pushq: {args.lane} is not in the queue (join first)\n{describe(state)}")
            return 2
        if lanes[0] == args.lane:
            print(f"pushq: {args.lane}'s turn. Rebase, then `pushq.py turn {args.lane}` after each step (build changed, "
                  f"tests, check) and right before the push; then `pushq.py done {args.lane}`")
            return 0
        if time.time() > deadline:
            print(f"pushq: still waiting (position {lanes.index(args.lane) + 1}); call wait again\n{describe(state)}")
            return 3
        time.sleep(POLL_S)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
