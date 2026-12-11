"""Fetch candidate CC0 sets into <out>/<set id>/ (NOT data/cache/textures: inputs.py lists every file there, so a new
set would make every region of every worktree stale). Untrusted downloads: maps only, by name, no extractall.

usage: python -I fetch_cand.py <out dir> <ph:asset | acg:asset> [...]
Prints each set's photos.py line with its pins."""
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import requests

AGENT = {"User-Agent": "vuckfield-pipeline/1.0 (texture fetch)"}
MAX = 200 * 1024 * 1024
out = Path(sys.argv[1])


def get(url):
    r = requests.get(url, headers=AGENT, timeout=180)
    r.raise_for_status()
    if len(r.content) > MAX:
        raise RuntimeError(url)
    return r.content


for spec in sys.argv[2:]:
    src, asset = spec.split(":", 1)
    if src == "acg":
        sid = f"ambientcg-{asset}"
        names = {"color": "Color", "normal": "NormalGL", "roughness": "Roughness", "ao": "AmbientOcclusion"}
        z = zipfile.ZipFile(io.BytesIO(get(f"https://ambientcg.com/get?file={asset}_2K-JPG.zip")))
        members = {Path(i.filename).name: i for i in z.infolist() if not i.is_dir()}
        files = {}
        for role, n in names.items():
            f = f"{asset}_2K-JPG_{n}.jpg"
            if f in members and members[f].file_size < MAX:
                files[role] = (f, z.read(members[f]))
        print(f"# {sid}: zip holds {sorted(members)}")
    else:
        sid = f"polyhaven-{asset}"
        names = {"color": "diff", "normal": "nor_gl", "roughness": "rough", "ao": "ao"}
        files = {}
        for role, n in names.items():
            f = f"{asset}_{n}_2k.jpg"
            try:
                files[role] = (f, get(f"https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/{asset}/{f}"))
            except requests.HTTPError as e:
                print(f"# {sid}: no {role} ({e})")
    d = out / sid
    d.mkdir(parents=True, exist_ok=True)
    pins = {}
    for role, (f, b) in files.items():
        (d / f).write_bytes(b)
        pins[role] = hashlib.sha256(b).hexdigest()
    fn = "_acg" if src == "acg" else "_ph"
    extra = "" if "ao" in pins or src == "ph" else ", ao=False"
    print(f'    {fn}("{asset}", {json.dumps(pins)}{extra}),')
