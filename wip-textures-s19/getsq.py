"""#172: fetch ambientCG's flat square colour previews (surface-preview SQ_Color) of the assets named, into <out>/.
   python -I getsq.py <out dir> <asset>..."""
import sys
from pathlib import Path

import requests

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for asset in sys.argv[2:]:
    url = f"https://acg-media.struffelproductions.com/file/ambientCG-Web/media/surface-preview/{asset}/{asset}_SQ_Color.jpg"
    r = requests.get(url, headers={"User-Agent": "texture-survey/1.0"}, timeout=60)
    r.raise_for_status()
    if len(r.content) > 20 * 1024 * 1024:
        raise RuntimeError("too large")
    (out / f"{asset}.jpg").write_bytes(r.content)
    print(asset, len(r.content))
