"""Decision IDs and the one-line index of decisions.md (D108.1). Stdlib only; run from anywhere.

    python world-builder/decisions.py next <issue>   the next free ID for a decision about issue #<issue>
    python world-builder/decisions.py index          rewrite world-builder/memory/decisions-index.md
    python world-builder/decisions.py check          what check.py runs: IDs well formed and unique, index in step

D1-D93 were numbered in one sequence, and four lanes raced for each next number (lessons 2026-12-08, textures).
Every decision since is keyed by the issue it belongs to: D<issue>.<n>, n counting from 1 per issue. An issue is
worked by one lane, so two lanes never reach for the same ID. A decision with no issue opens one first.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = ROOT / "world-builder" / "memory" / "decisions.md"
INDEX = ROOT / "world-builder" / "memory" / "decisions-index.md"
LEGACY_LAST = 93  # D1-D93: the old single sequence, closed on 2026-12-10
HEADING = re.compile(r"^## D(\d+)(?:\.(\d+))?: (.+)$", re.M)
INDEX_HEAD = """# Decisions index

One line per decision, in the order recorded, from `decisions.md`. Generated: `python world-builder/decisions.py
index` (check.py fails when it is out of step). Read the entry itself before acting on one. IDs: D1-D93 one
sequence; since D108.1, `D<issue>.<n>` (`python world-builder/decisions.py next <issue>`).

"""


def entries(text: str) -> list[dict]:
    """Each decision: its ID, title, date and issue (from its first line), and what superseded it."""
    out = []
    marks = list(HEADING.finditer(text))
    for i, m in enumerate(marks):
        body = text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        first = body.strip().splitlines()[0] if body.strip() else ""
        date = re.match(r"(\d{4}-\d{2}-\d{2})", first)
        sup = re.search(r"Superseded by (D\d+(?:\.\d+)?)", body)
        out.append({"id": f"D{m.group(1)}" + (f".{m.group(2)}" if m.group(2) else ""),
                    "number": int(m.group(1)), "n": int(m.group(2)) if m.group(2) else None,
                    "title": m.group(3).strip(), "date": date.group(1) if date else "",
                    "superseded_by": sup.group(1) if sup else None})
    return out


def index_text(text: str) -> str:
    lines = []
    for e in entries(text):
        tail = f" (superseded by {e['superseded_by']})" if e["superseded_by"] else ""
        lines.append(f"- **{e['id']}** {e['date']}: {e['title']}{tail}")
    return INDEX_HEAD + "\n".join(lines) + "\n"


def problems(text: str, index: str | None) -> list[str]:
    errors = []
    es = entries(text)
    legacy = [e["number"] for e in es if e["n"] is None]
    if legacy != list(range(1, LEGACY_LAST + 1)):
        late = [f"D{x}" for x in legacy if x > LEGACY_LAST]
        errors.append("decisions.md: " + (
            f"{', '.join(late)}: new decisions are D<issue>.<n> (python world-builder/decisions.py next <issue>)"
            if late else f"D1-D{LEGACY_LAST} must stay in order and complete, got {legacy}"))
    seen: dict[str, int] = {}
    for e in es:
        seen[e["id"]] = seen.get(e["id"], 0) + 1
    errors += [f"decisions.md: {i} recorded {k} times (each ID once; the later one takes the next free n)"
               for i, k in seen.items() if k > 1]
    keyed: dict[int, list[int]] = {}
    for e in es:
        if e["n"] is not None:
            keyed.setdefault(e["number"], []).append(e["n"])
    for issue, ns in keyed.items():
        if sorted(set(ns)) != list(range(1, max(ns) + 1)):
            errors.append(f"decisions.md: #{issue}'s decisions are {sorted(ns)}: n counts 1, 2, ... per issue")
    if index is not None and index != index_text(text):
        errors.append("decisions-index.md: out of step with decisions.md; run python world-builder/decisions.py index")
    return errors


def check() -> list[str]:
    text = DECISIONS.read_text(encoding="utf-8")
    return problems(text, INDEX.read_text(encoding="utf-8") if INDEX.exists() else "")


def next_id(issue: int) -> str:
    """The next free n for the issue, on this checkout and on origin/main (fetched or not: fetch first)."""
    texts = [DECISIONS.read_text(encoding="utf-8")]
    try:
        texts.append(subprocess.run(["git", "show", "origin/main:world-builder/memory/decisions.md"], cwd=ROOT,
                                    capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    except (OSError, subprocess.CalledProcessError):
        pass
    taken = [e["n"] for t in texts for e in entries(t) if e["number"] == issue and e["n"] is not None]
    return f"D{issue}.{max(taken, default=0) + 1}"


def main(argv: list[str]) -> int:
    if argv[:1] == ["next"] and len(argv) == 2 and argv[1].lstrip("#").isdigit():
        print(next_id(int(argv[1].lstrip("#"))))
        return 0
    if argv == ["index"]:
        INDEX.write_text(index_text(DECISIONS.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
        print(f"wrote {INDEX.relative_to(ROOT)}")
        return 0
    if argv == ["check"]:
        errs = check()
        for e in errs:
            print(f"FAIL {e}")
        return 1 if errs else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
