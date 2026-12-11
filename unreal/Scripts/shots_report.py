"""After an Unreal check (#103): the committed cameras' before/after pairs, and a screenshot-diff report.

    pipeline\\.venv\\Scripts\\python.exe -I unreal\\Scripts\\shots_report.py cameras --sha <commit>
        For every camera file the run shot (Saved/Vuckfield/plan.json's afters, prestart.json, automation.json): its
        pairs in Saved/Vuckfield/pairs/<file stem>-<sha>/NN_<id>.jpg (before above, after below, as compare_shots.py
        stacks them), each with its pixel-diff %, and a stub captions.txt (the file's notes, the diff, how the camera
        was placed). A camera with no before (the world level was not as last verified, or the camera was placed only
        on the new build, #139) is paired with nothing.
    ... shots_report.py diff --reference DIR --sha <commit> [--only world] [--name quick-<sha>]
        Every screenshot the run left in Saved/Vuckfield/screenshots/ against the same file under DIR (the last full
        run's: baseline-full; for a quick run the world shots as the run found them: previous): diff % per view,
        Saved/Vuckfield/reports/<name>/report.txt sorted by it, a pair for each view over THRESHOLD_PCT. Its second
        line says which files' bytes differ from those DIR's shots were drawn with (#146: a full imports every file,
        so `imports: N imported, M reused` is no byte check then). It speaks for the world level as a whole: a view
        carried over (D57) was shot earlier, on older bytes in regions it does not see.
    ... shots_report.py keep --into DIR [--only world]
        Copy the screenshots into DIR (replacing it): previous (before a run), baseline-full (after a full PASS), with
        plan.json's prints of what drew them when plan.json is the plan of the world level as recorded (kept_drawn).

Both shots are compared at a quarter of their size (box-averaged, DOWNSAMPLE): a pixel counts as changed when a channel
moves by more than PIXEL_DELTA of 255; a view, when over THRESHOLD_PCT of its pixels do. Calibrated on the first quick
run (351174a against 2fedd7e, #103): at full size, shimmer in dense foliage changed 1.8 % of an unchanged view's pixels
(Boothland Wood) and the new fine-grained grass lifted aerials to 2-3.6 %, over the first threshold (0.5 %, set on
c309a4b/316b726, before the ground batch); at a quarter, that view reads 0.58 %, aerials 0.66-0.89 %, while the smallest
real change seen (#96, one semi's roof) reads 1.32 %.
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
DOWNSAMPLE = 4
THRESHOLD_PCT = 1.0

_spec = importlib.util.spec_from_file_location("compare_shots", HERE / "compare_shots.py")
compare_shots = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(compare_shots)


def _small(path: Path) -> np.ndarray:
    im = Image.open(path).convert("RGB")
    if DOWNSAMPLE > 1:
        im = im.resize((max(1, im.width // DOWNSAMPLE), max(1, im.height // DOWNSAMPLE)), Image.BOX)
    return np.asarray(im, dtype=np.int16)


def diff_pct(a: Path, b: Path) -> float:
    """The share of pixels (%), at 1/DOWNSAMPLE size, where some channel differs by more than PIXEL_DELTA; 100 if the
    sizes differ."""
    if Image.open(a).size != Image.open(b).size:
        return 100.0
    A, B = _small(a), _small(b)
    return float((np.abs(A - B).max(axis=2) > PIXEL_DELTA).mean() * 100.0)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else None


def drawn(out: Path = OUT) -> dict | None:
    """{region or "world": {"fingerprint", "files": {file: SHA-1}}}: what plan.json says its run drew (check_plan's
    region_print and world_print). None if it lacks prints, or names fewer regions than its world places (a -Regions
    run's plan: the world level drew the others too, from bytes it does not name)."""
    p = load(out / "plan.json") or {}
    if not p.get("regions"):
        return None
    prints = dict(p["regions"])
    if p.get("world"):
        if not set(p["world"].get("regions", [])) <= set(p["regions"]):
            return None
        prints["world"] = p["world"]
    if any(not isinstance(v.get("files"), dict) for v in prints.values()):
        return None
    return {k: {"fingerprint": v.get("fingerprint"), "files": v["files"]} for k, v in prints.items()}


def kept_drawn(out: Path = OUT) -> dict | None:
    """drawn(), only if plan.json is the plan of the world level as recorded (verified.json's "level": its world and
    regions' fingerprints): keep runs before a quick run's plan is made, and a run since the last passing one may have
    planned other bytes and stopped, or have voided the level (check_plan.begin). Otherwise the shots kept have no
    prints, and the next diff says "not known" rather than compare the wrong ones."""
    now, p, lvl = drawn(out), load(out / "plan.json"), ((load(out / "verified.json") or {}).get("level") or {})
    if (now is None or "world" not in now or lvl.get("fingerprint") != now["world"]["fingerprint"]
            or lvl.get("regions") != {r: p["regions"][r]["fingerprint"] for r in p["world"].get("regions", [])}):
        return None
    return now


def new_bytes(was: dict | None, now: dict | None, ref: str) -> str:
    """One line (#146): the files whose bytes differ from those the reference shots were drawn with."""
    if not was or not now:
        where = "in plan.json" if was else "kept with the reference"
        return f"new bytes since {ref}: not known (no file prints {where})"
    parts, same = [], 0
    for key in sorted(set(was) | set(now)):
        if key not in now:
            parts.append(f"{key} (gone)")
            continue
        if key not in was:
            parts.append(f"{key} (new)")
            continue
        old, new = was[key]["files"], now[key]["files"]
        moved = [n for n, h in new.items() if old.get(n) != h]
        same += len(new) - len(moved)
        changed = sorted(moved) + sorted(f"{n} (gone)" for n in old.keys() - new.keys())
        if not changed and was[key]["fingerprint"] != now[key]["fingerprint"]:
            changed = ["its manifest only"]  # the importer reads collision and the viewpoints from it
        if changed:
            parts.append(f"{key}: {', '.join(changed)}")
    return f"new bytes since {ref}: {'; '.join(parts) or 'none'} ({same} files as then)"


def camera_pairs(sha: str, out: Path = OUT) -> dict:
    """{stem: pairs folder} for every camera file the run shot afters of."""
    pre, auto = load(out / "prestart.json") or {}, load(out / "automation.json") or {}
    plan = load(out / "plan.json") or {}
    shot = (auto.get("cameras") or {}).get("after", {})
    made = {}
    # the plan's afters (#139: with the cameras placed only after the pipeline), else prestart's placements
    for stem, f in (plan["cameras"] if "cameras" in plan else pre.get("cameras") or {}).items():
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
            # how it was placed, when that is news: moved, or nowhere clear (#139: a late camera's NOT CLEAR too)
            placed = f" [{how}]" if cam.get("moved") or "NOT CLEAR" in how else ""
            note = cam.get("note") or "(caption)"
            if not after.exists():
                lines.append(f"{name}: NOT SHOT after. {note}")
                continue
            if f.get("befores") in ("shoot", "kept") and not cam.get("late") and before.exists():
                pct = diff_pct(before, after)
                compare_shots.pair([str(before), str(after)], [before_label, f"after ({sha})"], [], None, False, 1600,
                                   str(folder / name))
                verdict = "no visible change" if pct <= THRESHOLD_PCT else f"{pct:.1f} % of pixels changed"
                lines.append(f"{name}: {note} [{verdict}; diff {pct:.2f} %]{placed}")
            else:
                compare_shots.pair([str(after)], [f"after ({sha}); no before"], [], None, False, 1600,
                                   str(folder / name))
                why = ("placed after the pipeline: the build before it had no ground there" if cam.get("late")
                       else "no before was shot")
                lines.append(f"{name}: {note} [after only: {why}]{placed}")
        for cid in f.get("missing", []):  # #139: placed on neither build; the file stays due
            lines.append(f"{cid}: NOT PLACED on the build before the change or after it: not shot")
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
    # previous is kept with the world level's verified commit, empty when a run since voided it (check_plan.begin)
    ref = meta.get("commit") or f"{reference.name} (kept with no commit)"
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
                           [f"{ref} ({level})", f"{sha}: {pct:.1f} % changed"], [], None,
                           False, 1600, str(report / f"{i:02d}_{level}__{view}.jpg"))
    lines = [f"{len(flagged)} of {len(rows)} views changed by more than {THRESHOLD_PCT} % of pixels "
             f"(a channel moving over {PIXEL_DELTA}/255), {sha} against {ref}:",
             new_bytes(meta.get("drawn"), drawn(out), ref)]
    lines += [f"  {pct:6.2f} %  {rel.as_posix()}" + ("  <- pair" if pct > THRESHOLD_PCT else "") for pct, rel in rows]
    if missing:
        lines.append(f"no reference for: {', '.join(missing)}")
    (report / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(lines[0])
    print(lines[1])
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
    prints = kept_drawn(out)
    (into / "meta.json").write_text(json.dumps({**meta, **({"drawn": prints} if prints else {})}, indent=2) + "\n",
                                    encoding="utf-8")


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
