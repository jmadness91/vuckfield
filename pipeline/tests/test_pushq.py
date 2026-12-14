"""world-builder/pushq.py's Unreal-check line (D108.12): what lanes may run beside a check, and when a recorded
step is stale. Stdlib only; no git, no tasklist (both are stubbed)."""
import importlib.util
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def pushq():
    spec = importlib.util.spec_from_file_location("pushq_under_test", ROOT / "world-builder" / "pushq.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _since(minutes_ago: float) -> str:
    return (datetime.now().astimezone() - timedelta(minutes=minutes_ago)).isoformat(timespec="seconds")


def _check(phase, minutes_ago=1.0):
    return {"phase": phase, "since": _since(minutes_ago), "tier": "Full", "sha": "abc1234", "pid": 4242}


LIGHT, BESIDE, STALE = "light work only", "the push turn's holder may build at --jobs 2", "its run is gone"


@pytest.mark.parametrize("phase, minutes_ago, editor, alive, want", [
    # a non-streamed run builds its pipeline step before any editor starts: not stale
    ("pipeline", 5, False, None, LIGHT),
    ("pipeline", 5, False, True, LIGHT),
    ("pipeline", 5, True, True, LIGHT),
    # the script died and no editor runs: stale
    ("pipeline", 5, False, False, STALE),
    ("unreal", 5, False, False, STALE),
    # the Unreal step always has an editor: none means it ended
    ("unreal", 5, False, None, STALE),
    ("unreal", 5, False, True, STALE),
    # after go.json the editor runs on when its script dies: it still holds the PC
    ("unreal", 5, True, False, BESIDE),
    ("unreal", 5, True, True, BESIDE),
    ("unreal", 5, True, None, BESIDE),
    ("pipeline", 5, True, False, LIGHT),
    # the host ($PID) can outlive the run: past the step's limit with no editor, stale even when alive
    ("pipeline", 61, False, True, STALE),
    ("pipeline", 59, False, True, LIGHT),
    ("unreal", 121, None, True, STALE),
    ("unreal", 119, None, True, BESIDE),
    # a long Unreal step with its editor still running is still running
    ("unreal", 200, True, True, BESIDE),
])
def test_the_check_line_says_what_may_run(pushq, phase, minutes_ago, editor, alive, want):
    line = pushq.describe_check(_check(phase, minutes_ago), editor, alive)
    assert want in line, line
    if want == BESIDE:
        assert "no Blender" in line
    if want != STALE:
        assert "abc1234" in line and f"{phase} step" in line


def test_no_record(pushq):
    assert pushq.describe_check(None, False) == "unreal: no check running"
    assert pushq.describe_check(None, None) == "unreal: no check running"
    assert LIGHT in pushq.describe_check(None, True)


def test_check_records_its_step_and_keeps_tier_sha_pid_until_end(pushq, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pushq, "_common", lambda: tmp_path)
    monkeypatch.setattr(pushq, "unreal_running", lambda: True)
    monkeypatch.setattr(pushq, "pid_alive", lambda pid: True)
    f = tmp_path / "vuckfield-check.json"

    assert pushq.main(["check", "pipeline", "--tier", "Quick", "--sha", "def5678", "--pid", "99"]) == 0
    rec = json.loads(f.read_text(encoding="utf-8"))
    assert (rec["phase"], rec["tier"], rec["sha"], rec["pid"]) == ("pipeline", "Quick", "def5678", 99)

    assert pushq.main(["check", "unreal"]) == 0
    rec = json.loads(f.read_text(encoding="utf-8"))
    assert (rec["phase"], rec["tier"], rec["sha"], rec["pid"]) == ("unreal", "Quick", "def5678", 99)

    capsys.readouterr()
    assert pushq.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "-Quick on def5678, unreal step" in out and BESIDE in out

    assert pushq.main(["check", "end"]) == 0
    assert not f.exists()
    assert pushq.main(["status"]) == 0
    assert "unreal: no check running" not in capsys.readouterr().out  # the stub says an editor runs
    monkeypatch.setattr(pushq, "unreal_running", lambda: False)
    assert pushq.main(["status"]) == 0
    assert "unreal: no check running" in capsys.readouterr().out


def test_status_passes_the_recorded_pid_to_the_liveness_test(pushq, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pushq, "_common", lambda: tmp_path)
    monkeypatch.setattr(pushq, "unreal_running", lambda: False)
    seen = []
    monkeypatch.setattr(pushq, "pid_alive", lambda pid: seen.append(pid) or False)
    assert pushq.main(["check", "pipeline", "--tier", "Full", "--sha", "abc", "--pid", "1234"]) == 0
    capsys.readouterr()
    assert pushq.main(["status"]) == 0
    assert seen == [1234]
    assert STALE in capsys.readouterr().out
