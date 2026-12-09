"""Copy the reviewer's missing / kinds4 / onesided scripts to s4/rv with the build root read from env VROOT."""
import re
from pathlib import Path

S = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\1965774a-332c-4802-989b-d025841a437e\scratchpad\s4")
for f in ("missing", "kinds4", "onesided"):
    s = (S / "review" / f"{f}.py").read_text()
    s = s.replace(r'root=r"c:\source\vuckfield-textures"', 'root=__import__("os").environ["VROOT"]')
    s = s.replace(r'rf"c:\source\vuckfield-textures\build\regions\{region}\buildings.glb"',
                  '__import__("os").environ["VROOT"] + rf"\\build\\regions\\{region}\\buildings.glb"')
    (S / "rv" / f"{f}.py").write_text(s)
    print(f, s.count("VROOT"), len(re.findall(r"vuckfield-textures", s)))
