"""#172 candidates: download an ambientCG set's 2K-JPG zip and keep only its colour and normal maps (read by exact
member name, no extractall), into <out>/<asset>/.   python -I getcand.py <out dir> <asset>..."""
import io
import sys
import zipfile
from pathlib import Path

import requests

out = Path(sys.argv[1])
for asset in sys.argv[2:]:
    r = requests.get(f"https://ambientcg.com/get?file={asset}_2K-JPG.zip", headers={"User-Agent": "texture-survey/1.0"},
                     timeout=180)
    r.raise_for_status()
    if len(r.content) > 200 * 1024 * 1024:
        raise RuntimeError("too large")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    (out / asset).mkdir(parents=True, exist_ok=True)
    for role in ("Color", "NormalGL"):
        name = f"{asset}_2K-JPG_{role}.jpg"
        if name in z.namelist():
            (out / asset / name).write_bytes(z.read(name))
    print(asset, len(r.content), sorted(z.namelist()))
