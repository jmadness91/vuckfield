"""After an Unreal check (#103): the committed cameras' before/after pairs, and a screenshot-diff report.

    pipeline\\.venv\\Scripts\\python.exe -I unreal\\Scripts\\shots_report.py cameras --sha <commit>
        For every camera file the run shot (Saved/Vuckfield/prestart.json, automation.json): its pairs in
        Saved/Vuckfield/pairs/<file stem>-<sha>/NN_<id>.jpg (before above, after below, as compare_shots.py stacks
        them), each with its pixel-diff %, and a stub captions.txt (the file's notes, the diff, how the camera was
        placed). A camera with no before (the world level was not as last verified) is paired with nothing.
    ... shots_report.py diff --reference DIR --sha <commit> [--only world] [--name quick-<sha>]
        Every screenshot the run left in Saved/Vuckfield/screenshots/ against the same file under DIR (the last full
        run's: baseline-full; for a quick run the world shots as the run found them: previous): diff % per view,
        Saved/Vuckfield/reports/<name>/report.txt sorted by it, a pair for each view over THRESHOLD_PCT.
    ... shots_report.py keep --into DIR [--only world]
        Copy the screenshots into DIR (replacing it): previous (before a run), baseline-full (after a full PASS).

A pixel counts as changed when a channel moves by more than PIXEL_DELTA of 255; a view, when over THRESHOLD_PCT of its
pixels do. Calibrated on c309a4b and 316b726 (D47's pair of runs): unchanged street views differ in at most 0.02 % of
pixels at 24, aerials (foliage shimmer) in up to 0.36 %.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "Saved" / "Vuckfield"
PIXEL_DELTA = 24
THRESHOLD_PCT = 0.5

_spec = importlib.util.spec_from_file_location("compare_shots", HERE / "compare_shots.py")
compare_shots = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(compare_shots)


def diff_pct(a: Path, b: Path) -> float:
    """The share of pixels (%) where some channel differs by more than PIXEL_DELTA; 100 if the sizes differ."""
    A = np.asarray(Image.open(a).convert("RGB"), dtype=np.int16)
    B = np.asarray(Image.open(b).convert("RGB"), dtype=np.int16)
    if A.shape != B.shape:
        return 100.0
    return float((np.abs(A - B).max(axis=2) > PIXEL_DELTA).mean() * 100.0)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else None


def camera_pairs(sha: str, out: Path = OUT) -> dict:
    """{stem: pairs folder} for every camera file the run shot afters of."""
    pre, auto = load(out / "prestart.json") or {}, load(out / "automation.json") or {}
    shot = (auto.get("cameras") or {}).get("after", {})
    made = {}
    for stem, f in (pre.get("cameras") or {}).items():
        if stem not in shot:
            continue
        folder = out / "pairs" / f"{stem}-{sha}"
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        before_label = f"before (the level as verified on {f.get('level_commit')})"
        lines = [f"{stem}: {f.get('what') or ''} (issue {f.get('issue')}, {f.get('lane')}); befores {f.get('befores')}"
                 f"; after {sha}, run {auto.get('verdict')}", ""]
        for i, cam in enumerate(f["cameras"], 1):
            name = f"{i:02d}_{cam['id']}.jpg"
            after = out / "cameras" / stem / "after" / f"{cam['id']}.png"
            before = out / "cameras" / stem / "before" / f"{cam['id']}.png"
            how = cam.get("how", "")
            note = cam.get("note") or "(caption)"
            if not after.exists():
                lines.append(f"{name}: NOT SHOT after. {note}")
                continue
            if f.get("befores") in ("shoot", "kept") and before.exists():
                pct = diff_pct(before, after)
                compare_shots.pair([str(before), str(after)], [before_label, f"after ({sha})"], [], None, False, 1600,
                                   str(folder / name))
                verdict = "no visible change" if pct <= THRESHOLD_PCT else f"{pct:.1f} % of pixels changed"
                lines.append(f"{name}: {note} [{verdict}; diff {pct:.2f} %]" + (f" [{how}]" if cam.get("moved") else ""))
            else:
                compare_shots.pair([str(after)], [f"after ({sha}); no before"], [], None, False, 1600,
                                   str(folder / name))
                lines.append(f"{name}: {note} [after only: no before was shot]" + (f" [{how}]" if cam.get("moved") else ""))
        (folder / "captions.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        made[stem] = str(folder)
    return made


def diff_report(reference: Path, sha: str, name: str, only: str | None = None, out: Path = OUT) -> Path | None:
    """report.txt and pairs of the views over THRESHOLD_PCT, of screenshots/ against reference/."""
    shots = out / "screenshots"
    if not reference.exists() or not shots.exists():
        return None
    report = out / "reports" / name
    if report.exists():
        shutil.rmtree(report)
    report.mkdir(parents=True)
    meta = load(reference / "meta.json") or {}
    rows, missing = [], []
    for new in sorted(shots.rglob("*.png")):
        rel = new.relative_to(shots)
        if only and rel.parts[0] != only:
            continue
        old = reference / rel
        if not old.exists():
            missing.append(str(rel))
            continue
        rows.append((diff_pct(old, new), rel))
    rows.sort(key=lambda r: -r[0])
    flagged = [(pct, rel) for pct, rel in rows if pct > THRESHOLD_PCT]
    for i, (pct, rel) in enumerate(flagged, 1):
        level, view = rel.parts[0], rel.stem
        compare_shots.pair([str(reference / rel), str(shots / rel)],
                           [f"{meta.get('commit', reference.name)} ({level})", f"{sha}: {pct:.1f} % changed"], [], None,
                           False, 1600, str(report / f"{i:02d}_{level}__{view}.jpg"))
    lines = [f"{len(flagged)} of {len(rows)} views changed by more than {THRESHOLD_PCT} % of pixels "
             f"(a channel moving over {PIXEL_DELTA}/255), {sha} against {meta.get('commit', reference)}:"]
    lines += [f"  {pct:6.2f} %  {rel.as_posix()}" + ("  <- pair" if pct > THRESHOLD_PCT else "") for pct, rel in rows]
    if missing:
        lines.append(f"no reference for: {', '.join(missing)}")
    (report / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(lines[0])
    for pct, rel in flagged[:12]:
        print(f"  {pct:6.2f} %  {rel.as_posix()}")
    print(f"report: {report}")
    return report


def keep(into: Path, only: str | None, meta: dict, out: Path = OUT) -> None:
    src = out / "screenshots" / (only or "")
    dest = into / (only or "")
    if into.exists():
        shutil.rmtree(into)
    if src.exists():
        shutil.copytree(src, dest)
    into.mkdir(parents=True, exist_ok=True)
    (into / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cameras")
    c.add_argument("--sha", required=True)
    d = sub.add_parser("diff")
    d.add_argument("--reference", required=True, type=Path)
    d.add_argument("--sha", required=True)
    d.add_argument("--name")
    d.add_argument("--only")
    k = sub.add_parser("keep")
    k.add_argument("--into", required=True, type=Path)
    k.add_argument("--only")
    k.add_argument("--commit", default="")
    a = ap.parse_args(argv)
    if a.cmd == "cameras":
        for stem, folder in camera_pairs(a.sha).items():
            print(f"pairs {stem}: {folder}")
        return 0
    if a.cmd == "diff":
        diff_report(a.reference, a.sha, a.name or f"diff-{a.sha}", a.only)
        return 0
    keep(a.into, a.only, {"commit": a.commit})
    return 0


if __name__ == "__main__":
    sys.exit(main())
