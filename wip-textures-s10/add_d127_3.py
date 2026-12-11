"""Append the D127.3 draft (d127_2.md) to decisions.md and its line to decisions-index.md, on the wip branch; its
"Measured:" line is filled at the gate, before the push.

usage: python -I add_d127_3.py <repo>"""
import sys
from pathlib import Path

repo = Path(sys.argv[1])
draft = (Path(__file__).parent / "d127_2.md").read_text(encoding="utf-8").strip("\n")
assert draft.startswith("## D127.3: ")
for rel, text in (("world-builder/memory/decisions.md", draft),
                  ("world-builder/memory/decisions-index.md",
                   "- **D127.3** 2026-12-11: The paving is drawn by its pieces: footway asphalt, 450 mm concrete flags, "
                   "an unsealed path; kerbs are drawn precast units, their UVs along the rim")):
    p = repo / rel
    raw = p.read_bytes()
    crlf = b"\r\n" in raw
    t = raw.decode("utf-8").replace("\r\n", "\n")
    if "D127.3" in t:
        raise SystemExit(f"{rel} already has D127.3")
    t = t.rstrip("\n") + "\n" + text + "\n"
    p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
    print("appended", rel)
