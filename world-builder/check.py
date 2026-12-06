"""World-Builder integrity check. Stdlib only; run from anywhere: python world-builder/check.py

Fails (exit 1) on anything that would make the next session start from a broken or misleading state.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE_SECTIONS = ["## Now", "## Done this session", "## Next", "## Blocked / waiting on user"]
STATE_MAX_LINES = 100
REGION_KEYS = {"id", "name", "crs", "bbox_bng", "origin_bng", "terrain", "landmarks", "acceptance"}
BACKLOG = ROOT / "world-builder" / "backlog"
BACKLOG_KEYS = ["id", "title", "state", "labels", "milestone", "created", "closed", "github"]


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    return dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)


def check_backlog() -> list[str]:
    """Each item must port 1:1 to a GitHub issue (backlog/README.md is the contract)."""
    errors: list[str] = []
    readme = (BACKLOG / "README.md").read_text(encoding="utf-8")
    allowed = set(re.findall(r"^\| `([a-z]+:[a-z0-9-]+)` \|", readme, re.M))
    milestones = set(re.findall(r"^## (M\d+):", (ROOT / "world-builder" / "roadmap.md").read_text(), re.M))
    seen: dict[int, str] = {}
    for p in sorted(BACKLOG.glob("[0-9][0-9][0-9][0-9]-*.md")):
        rel = p.relative_to(ROOT)
        fm = {k.strip(): v.strip() for k, v in frontmatter(p).items()}
        missing = [k for k in BACKLOG_KEYS if k not in fm]
        if missing:
            errors.append(f"{rel}: front matter missing {missing}")
            continue
        if not fm["id"].isdigit() or int(fm["id"]) != int(p.name[:4]):
            errors.append(f"{rel}: id {fm['id']!r} must equal the filename number")
        elif int(fm["id"]) in seen:
            errors.append(f"{rel}: id {fm['id']} also used by {seen[int(fm['id'])]}")
        else:
            seen[int(fm["id"])] = p.name
        if not fm["title"]:
            errors.append(f"{rel}: empty title")
        if fm["state"] not in ("open", "closed"):
            errors.append(f"{rel}: state must be open or closed, not {fm['state']!r}")
        labels = [x.strip() for x in fm["labels"].strip("[]").split(",") if x.strip()]
        unknown = [x for x in labels if x not in allowed]
        if unknown:
            errors.append(f"{rel}: unknown labels {unknown} (add them to backlog/README.md first)")
        for prefix, rule in (("type:", 1), ("priority:", 1), ("area:", 0)):
            n = sum(x.startswith(prefix) for x in labels)
            if (rule and n != 1) or (not rule and n < 1):
                errors.append(f"{rel}: needs {'exactly one' if rule else 'at least one'} {prefix} label")
        if fm["milestone"] and fm["milestone"] not in milestones:
            errors.append(f"{rel}: milestone {fm['milestone']!r} is not a roadmap.md milestone {sorted(milestones)}")
        for key in ("created", "closed"):
            if fm[key] and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fm[key]):
                errors.append(f"{rel}: {key} must be YYYY-MM-DD")
        if fm["state"] == "closed" and not fm["closed"]:
            errors.append(f"{rel}: closed items need a closed date")
        body = p.read_text(encoding="utf-8")
        if fm["state"] == "open" and not re.search(r"^## Done when", body, re.M):
            errors.append(f"{rel}: open items need a '## Done when' section")
    return errors


def check() -> list[str]:
    errors: list[str] = []
    errors += check_backlog()

    for p in sorted((ROOT / ".claude" / "agents").glob("*.md")):
        fm = {k.strip(): v.strip() for k, v in frontmatter(p).items()}
        if fm.get("name") != p.stem or not fm.get("description"):
            errors.append(f"{p.relative_to(ROOT)}: frontmatter needs name={p.stem!r} and a description")

    for p in sorted((ROOT / ".claude" / "skills").glob("*/SKILL.md")):
        fm = {k.strip(): v.strip() for k, v in frontmatter(p).items()}
        if fm.get("name") != p.parent.name or not fm.get("description"):
            errors.append(f"{p.relative_to(ROOT)}: frontmatter needs name={p.parent.name!r} and a description")

    state = ROOT / "world-builder" / "STATE.md"
    if not state.exists():
        errors.append("world-builder/STATE.md missing")
    else:
        text = state.read_text(encoding="utf-8")
        errors += [f"STATE.md: missing section {s!r}" for s in STATE_SECTIONS if s not in text]
        if len(text.splitlines()) > STATE_MAX_LINES:
            errors.append(f"STATE.md: {len(text.splitlines())} lines > {STATE_MAX_LINES}; move detail to memory/")
        if not re.search(r"Last updated: \d{4}-\d{2}-\d{2}", text):
            errors.append("STATE.md: needs 'Last updated: YYYY-MM-DD'")

    numbers = [int(n) for n in re.findall(r"^## D(\d+):", (ROOT / "world-builder/memory/decisions.md").read_text(), re.M)]
    if numbers != list(range(1, len(numbers) + 1)):
        errors.append(f"decisions.md: numbering must be 1..n in order, got {numbers}")

    for p in sorted((ROOT / "regions").glob("*.json")):
        raw = json.loads(p.read_text())
        missing = REGION_KEYS - raw.keys()
        if missing:
            errors.append(f"{p.relative_to(ROOT)}: missing keys {sorted(missing)}")
        if raw.get("id") != p.stem:
            errors.append(f"{p.relative_to(ROOT)}: id must equal filename")
        build = ROOT / "build" / "regions" / p.stem
        manifest = build / "manifest.json"
        if not manifest.exists():
            continue  # builds are local, not committed (D17); validated when present
        m = json.loads(manifest.read_text())
        if m.get("region") != p.stem:
            errors.append(f"{manifest.relative_to(ROOT)}: region field {m.get('region')!r} != {p.stem!r}")
        outputs = [(key, info["file"], info["bytes"]) for key, info in m.get("files", {}).items()]
        if "landscape" in m:
            outputs.append(("landscape", m["landscape"]["heightmap"], m["landscape"]["bytes"]))
        if "trees" in m:
            outputs.append(("trees", m["trees"]["file"], m["trees"]["bytes"]))
            outputs += [(f"trees {k}", v["file"], v["bytes"]) for k, v in m["trees"]["prototypes"].items()]
        for key, name, size in outputs:
            f = build / name
            if not f.exists():
                errors.append(f"{manifest.relative_to(ROOT)}: {key} -> {name} missing")
            elif f.stat().st_size != size:
                errors.append(f"{f.relative_to(ROOT)}: size differs from manifest (hand-edited or stale)")
        built_landmarks = {lm["id"] for lm in m.get("landmarks", [])}
        for lm in raw.get("landmarks", []):
            if lm["id"] not in built_landmarks:
                errors.append(f"{manifest.relative_to(ROOT)}: landmark {lm['id']!r} not built; rebuild region")

    errors += check_build_not_tracked()
    return errors


def check_build_not_tracked() -> list[str]:
    """D17: generated outputs are rebuilt locally, never committed."""
    try:
        tracked = subprocess.run(["git", "ls-files", "build"], cwd=ROOT, capture_output=True, text=True,
                                 check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return []  # not a git checkout (e.g. an exported copy): nothing to check
    return [f"{t}: generated output is tracked by git; `git rm --cached` it (D17)" for t in tracked[:5]] + (
        [f"... and {len(tracked) - 5} more"] if len(tracked) > 5 else [])


def main() -> int:
    errors = check()
    for e in errors:
        print(f"FAIL {e}")
    print("world-builder check:", "OK" if not errors else f"{len(errors)} problem(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
