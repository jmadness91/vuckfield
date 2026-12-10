"""A settle sweep's report (#121): how far each (move, load) settle's shots are from the reference, against the noise.

    pipeline\\.venv\\Scripts\\python.exe -I unreal\\Scripts\\settle_report.py unreal\\Saved\\Vuckfield\\experiments\\<name>

Reads <name>\\summary.json from `experiment.ps1 -Sweep` (vuckfield_ue/experiment.py). At each view the reference was
shot first and last: their difference is the noise floor there (foliage shimmer, temporal noise, anything that drifts
over the minute between them). Each configuration's shot is compared with both references by the checks' own metric
(shots_report.diff_pct: the % of pixels, at a quarter size, where a channel moves more than PIXEL_DELTA/255), and by its
mean luma (exposure still adapting moves every pixel a little, which the % misses), and counts the nearer of the two:
a place's light can drift over the minute spent there whatever the settle (settle-121: two views' mean luma moved
1.3 and 1.8 from the first reference to the last, the shots between following the clock, not their settle).
A configuration is enough at a view when its diff is within MARGIN_PCT of the noise there, under SHORT_OF_PCT, and
its mean luma within LUMA_DELTA of a reference's. Writes <name>\\settle_report.txt and prints it.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import statistics
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("shots_report", HERE / "shots_report.py")
shots_report = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(shots_report)

MARGIN_PCT = 0.25   # over the noise floor at that view
SHORT_OF_PCT = 0.5  # half the checks' THRESHOLD_PCT (1.0): a settle must not spend the margin the diff report needs
LUMA_DELTA = 1.0    # mean luma, 0-255


def mean_luma(path: Path) -> float:
    a = np.asarray(Image.open(path).convert("RGB"), dtype=np.float64)
    return float((a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722).mean())


def measure(summary: dict, base: Path) -> dict:
    """{view: {"noise": %, "runs": [{"variant", "move_s", "load_s", "diff", "dluma", "move_frames", ...}]}}."""
    by_view: dict[str, list[dict]] = {}
    for s in summary["shots"]:
        by_view.setdefault(s["view"], []).append(s)
    out = {}
    for view, shots in by_view.items():
        shots = sorted(shots, key=lambda s: s["index"])
        if len(shots) < 3 or shots[0]["variant"] != "ref" or shots[-1]["variant"] != "ref":
            raise ValueError(f"{view}: want the reference first and last and a configuration between")
        if not all(s.get("ok") for s in shots):
            out[view] = {"error": "missing shots: " + ", ".join(s["variant"] for s in shots if not s.get("ok"))}
            continue
        path = lambda s: base / Path(s["file"]).name  # noqa: E731 - the folder may have moved since the run
        ref, last = path(shots[0]), path(shots[-1])
        ref_luma, last_luma = mean_luma(ref), mean_luma(last)
        runs = []
        for s in shots[1:-1]:
            lum = mean_luma(path(s))
            runs.append({**{k: s.get(k) for k in ("variant", "move_s", "load_s", "move_frames", "load_frames",
                                                  "loading_s", "task_s", "png_s")},
                         "diff": min(shots_report.diff_pct(path(s), ref), shots_report.diff_pct(path(s), last)),
                         "dluma": min(lum - ref_luma, lum - last_luma, key=abs)})
        out[view] = {"noise": shots_report.diff_pct(last, ref), "dluma_noise": mean_luma(last) - ref_luma,
                     "runs": runs, "png_s": [s.get("png_s") for s in shots], "task_s": [s.get("task_s") for s in shots]}
    return out


def enough(run: dict, noise: float) -> bool:
    return run["diff"] <= noise + MARGIN_PCT and run["diff"] <= SHORT_OF_PCT and abs(run["dluma"]) <= LUMA_DELTA


def report(views: dict) -> list[str]:
    good = {v: d for v, d in views.items() if "error" not in d}
    lines = [f"{len(good)} views measured" + (f"; {len(views) - len(good)} incomplete: "
                                              + "; ".join(f"{v}: {d['error']}" for v, d in views.items() if v not in good)
                                              if len(good) < len(views) else "")]
    if not good:
        return lines
    variants = [r["variant"] for r in next(iter(good.values()))["runs"]]
    lines.append(f"diff % against the nearer reference (and mean luma change); noise = the references' own; "
                 f"enough = within {MARGIN_PCT} of noise, under {SHORT_OF_PCT} %, luma within {LUMA_DELTA}")
    lines.append(f"{'view':42s} {'noise':>12s}  " + "  ".join(f"{v:>16s}" for v in variants))
    for view, d in good.items():
        cells = []
        for r in d["runs"]:
            mark = " " if enough(r, d["noise"]) else "*"
            cells.append(f"{r['diff']:6.2f} ({r['dluma']:+5.1f}){mark}")
        lines.append(f"{view:42s} {d['noise']:5.2f} ({d['dluma_noise']:+4.1f})  " + "  ".join(f"{c:>16s}" for c in cells))
    lines.append("")
    passing = []
    for i, v in enumerate(variants):
        runs = [(d["runs"][i], d["noise"]) for d in good.values()]
        ok = all(enough(r, n) for r, n in runs)
        frames = [r["move_frames"] + r["load_frames"] for r, _ in runs if r.get("move_frames") is not None]
        settle = runs[0][0]["move_s"] + runs[0][0]["load_s"]
        lines.append(f"{v:16s} settle {settle:4.2f} s: worst diff {max(r['diff'] for r, _ in runs):5.2f} %, worst over noise "
                     f"{max(r['diff'] - n for r, n in runs):+5.2f}, worst luma {max(abs(r['dluma']) for r, _ in runs):4.1f}; "
                     f"frames waited median {statistics.median(frames) if frames else '?'}; "
                     f"{'ENOUGH at every view' if ok else 'not enough at ' + str(sum(not enough(r, n) for r, n in runs)) + ' view(s)'}")
        if ok:
            passing.append((settle, v))
    pngs = [p for d in good.values() for p in d["png_s"] if p is not None]
    tasks = [t for d in good.values() for t in d["task_s"] if t is not None]
    if pngs:
        lines.append(f"PNG complete after the task: median {statistics.median(pngs):.3f} s, max {max(pngs):.3f} s; "
                     f"the task itself: median {statistics.median(tasks):.3f} s, max {max(tasks):.3f} s")
    lines.append(f"shortest enough: {min(passing)[1]} ({min(passing)[0]:g} s)" if passing else "shortest enough: none")
    return lines


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("folder", type=Path, help="unreal\\Saved\\Vuckfield\\experiments\\<name>")
    a = p.parse_args(argv)
    summary = json.loads((a.folder / "summary.json").read_text(encoding="utf-8-sig"))
    if not summary["spec"].get("sweep"):
        print(f"{a.folder}: not a settle sweep (no 'sweep' in its spec)")
        return 2
    lines = report(measure(summary, a.folder))
    (a.folder / "settle_report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
