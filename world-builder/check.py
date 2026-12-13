"""World-Builder integrity check. Stdlib only; run from anywhere: python world-builder/check.py

Fails (exit 1) on anything that would make the next session start from a broken or misleading state.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decisions  # noqa: E402  (world-builder/decisions.py, stdlib only)
import lane_agents  # noqa: E402  (world-builder/lane_agents.py, stdlib only)

ROOT = Path(__file__).resolve().parents[1]
STATE_SECTIONS = ["## Now", "## Lanes", "## Unreal check", "## Owner asks"]
STATE_MAX_LINES = 70
LANES = ROOT / "world-builder" / "lanes"
LANE_SECTIONS = ["## Now", "## Done this session", "## Next", "## Blocked / waiting on user"]
LANE_MAX_LINES = 80
REGION_KEYS = {"id", "name", "crs", "bbox_bng", "origin_bng", "terrain", "landmarks", "acceptance"}
BACKLOG = ROOT / "world-builder" / "backlog"


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    return dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)


def check_backlog() -> list[str]:
    """The backlog is GitHub Issues (D32); backlog/README.md is its contract. No item files come back."""
    return [f"{p.relative_to(ROOT)}: the backlog is GitHub Issues now (D32); `gh issue create` instead"
            for p in sorted(BACKLOG.glob("[0-9][0-9][0-9][0-9]-*.md"))]


def check_state() -> list[str]:
    """STATE.md is the shared index; each lane keeps its own state file (D31)."""
    errors: list[str] = []
    state = ROOT / "world-builder" / "STATE.md"
    if not state.exists():
        return ["world-builder/STATE.md missing"]
    text = state.read_text(encoding="utf-8")
    errors += [f"STATE.md: missing section {s!r}" for s in STATE_SECTIONS if s not in text]
    if len(text.splitlines()) > STATE_MAX_LINES:
        errors.append(f"STATE.md: {len(text.splitlines())} lines > {STATE_MAX_LINES}; move detail to memory/")
    if not re.search(r"Last updated: \d{4}-\d{2}-\d{2}", text):
        errors.append("STATE.md: needs 'Last updated: YYYY-MM-DD'")
    listed = set(re.findall(r"^\| `?([a-z][a-z0-9-]*)`? \|.*lanes/\1\.md", text, re.M))
    files = {p.stem for p in LANES.glob("*.md") if p.stem != "README"}
    errors += [f"STATE.md: lane {x!r} has no world-builder/lanes/{x}.md" for x in sorted(listed - files)]
    errors += [f"world-builder/lanes/{x}.md: not in STATE.md's Lanes table" for x in sorted(files - listed)]
    for name in sorted(files):
        lane = LANES / f"{name}.md"
        t = lane.read_text(encoding="utf-8")
        errors += [f"lanes/{name}.md: missing section {s!r}" for s in LANE_SECTIONS if s not in t]
        if len(t.splitlines()) > LANE_MAX_LINES:
            errors.append(f"lanes/{name}.md: {len(t.splitlines())} lines > {LANE_MAX_LINES}; move detail to memory/")
        if not re.search(r"Last updated: \d{4}-\d{2}-\d{2}", t):
            errors.append(f"lanes/{name}.md: needs 'Last updated: YYYY-MM-DD'")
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

    errors += check_state()

    errors += decisions.check()  # D1-D93 in sequence, then D<issue>.<n> (D108.1); the index in step
    errors += lane_agents.check()  # the four lane agents built from one common block (D108.8)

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
    errors += check_unreal_content_not_tracked()
    errors += check_control_characters()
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


UE_OURS = "unreal/Content/Python/"  # the importer: the one folder under unreal/Content that is committed
# Where UE-only packs land (Fab's plugin, the launcher's "Add to project", old Bridge imports) and a name no pack has
# yet: each must be ignored. Our own Python must not be.
UE_PACK_PROBES = ["unreal/Content/Fab/Megascans/3D/tree/tree.uasset", "unreal/Content/Megascans/x.uasset",
                  "unreal/Content/Megaplant_Library/x.uasset", "unreal/Content/Vehicle/x.uasset",
                  "unreal/Content/AnyNewPack/Maps/x.umap", "unreal/Content/x.uasset"]
UE_OURS_PROBE = UE_OURS + "vuckfield_ue/new_module.py"


def check_unreal_content_not_tracked(root: Path = ROOT) -> list[str]:
    """D155.1, D155.2: UE-only art (Fab packs) stays in the unreal lane's project, never committed or seeded (the repo
    is public, D19): nothing under unreal/Content but our Python is tracked, and every pack folder is ignored."""
    try:
        tracked = subprocess.run(["git", "ls-files", "-z", "--", "unreal/Content"], cwd=root, capture_output=True,
                                 text=True, check=True).stdout.split("\0")
        probe = subprocess.run(["git", "check-ignore", "--no-index", "--", *UE_PACK_PROBES, UE_OURS_PROBE],
                               cwd=root, capture_output=True, text=True)
    except (OSError, subprocess.CalledProcessError):
        return []  # not a git checkout (e.g. an exported copy): nothing to check
    if probe.returncode not in (0, 1):
        return [f"git check-ignore failed ({probe.returncode}): {probe.stderr.strip()}"]
    stray = [t for t in tracked if t and not t.startswith(UE_OURS)]
    errors = [f"{t}: tracked under unreal/Content outside Python/; UE-only art is never committed (D155.1): "
              "`git rm --cached` it" for t in stray[:5]] + ([f"... and {len(stray) - 5} more"] if len(stray) > 5 else [])
    ignored = set(probe.stdout.splitlines())
    errors += [f"{p}: not git-ignored; .gitignore and unreal/.gitignore ignore unreal/Content/* but Python/ (D155.2)"
               for p in UE_PACK_PROBES if p not in ignored]
    if UE_OURS_PROBE in ignored:
        errors.append(f"{UE_OURS_PROBE}: git-ignored, so a new importer file would not be committed; keep "
                      "!unreal/Content/Python/ after unreal/Content/* (D155.2)")
    return errors


TEXT = ["CLAUDE.md", ".claude/**/*.md", "world-builder/**/*.md", "world-builder/**/*.py", "world-builder/**/*.json",
        "regions/*.json", "world.json"]
CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f]")  # tab and a lone CR included: `\t`, `\r` are eaten escapes too


def check_control_characters() -> list[str]:
    """A Windows path written through a heredoc or a plain Python string loses its backslashes to escapes (`\\v`,
    `\\b`, `\\t`, `\\r`): five times by 2026-12-10 (lessons, Promoted 4). None belongs in the framework's text files.
    Read as bytes: text mode would turn a lone CR into a line break and hide it."""
    errors = []
    for pattern in TEXT:
        for p in sorted(ROOT.glob(pattern)):
            for i, line in enumerate(p.read_bytes().decode("utf-8", errors="replace").split("\n"), 1):
                m = CONTROL.search(line[:-1] if line.endswith("\r") else line)
                if m:
                    errors.append(f"{p.relative_to(ROOT)}:{i}: control character {m.group()!r} (a backslash eaten "
                                  "by a heredoc or Python string? write paths with the Write tool or raw strings)")
    return errors


def main() -> int:
    errors = check()
    for e in errors:
        print(f"FAIL {e}")
    print("world-builder check:", "OK" if not errors else f"{len(errors)} problem(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
