"""#172: download an ambientCG set's 2K-JPG zip and keep its colour, normal (GL), roughness and occlusion maps (read
by exact member name, no extractall) into <out>/ambientcg-<asset>/, printing each map's sha256 and the zip's members.
   python -I getset.py <out dir> <asset>..."""
import hashlib
import io
import sys
import zipfile
from pathlib import Path

import requests

out = Path(sys.argv[1])
for asset in sys.argv[2:]:
    r = requests.get(f"https://ambientcg.com/get?file={asset}_2K-JPG.zip",
                     headers={"User-Agent": "texture-survey/1.0"}, timeout=180)
    r.raise_for_status()
    if len(r.content) > 200 * 1024 * 1024:
        raise RuntimeError("too large")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = {Path(i.filename).name: i for i in z.infolist() if not i.is_dir()}
    print(asset, len(r.content), sorted(names))
    d = out / f"ambientcg-{asset}"
    d.mkdir(parents=True, exist_ok=True)
    for role in ("Color", "NormalGL", "Roughness", "AmbientOcclusion"):
        name = f"{asset}_2K-JPG_{role}.jpg"
        if name in names:
            if names[name].file_size > 200 * 1024 * 1024:
                raise RuntimeError("member too large")
            b = z.read(names[name])
            (d / name).write_bytes(b)
            print(f"  {role}: {hashlib.sha256(b).hexdigest()}")
        else:
            print(f"  {role}: absent")
