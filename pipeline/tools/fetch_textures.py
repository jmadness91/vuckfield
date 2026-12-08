"""Download the photographic CC0 texture sets (photos.SETS, D76) into data/cache/textures/<set id>/.

Downloads are untrusted data: run this with `python -I`, nothing in a download is executed or imported, a zip is
read member by member (only the pinned maps, by exact name; no extractall), and each map must match its sha256 pin
in photos.py before it is kept. Sets already present and matching are skipped.

    python -I tools/fetch_textures.py            # fetch what is missing
    python -I tools/fetch_textures.py --pin      # print the sha256 of each map fetched (to pin a NEW set)
"""
import argparse
import hashlib
import io
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vuckfield.photos import SETS, TEXTURES_DIR, PhotoSet  # noqa: E402

AGENT = {"User-Agent": "vuckfield-pipeline/1.0 (texture fetch)"}
MAX_BYTES = 200 * 1024 * 1024  # a 2K set is about 15 MB; anything far larger is not what was asked for


def _get(url: str) -> bytes:
    r = requests.get(url, headers=AGENT, timeout=180, stream=True)
    r.raise_for_status()
    out = io.BytesIO()
    for chunk in r.iter_content(1 << 20):
        out.write(chunk)
        if out.tell() > MAX_BYTES:
            raise RuntimeError(f"{url}: more than {MAX_BYTES} bytes")
    return out.getvalue()


def _maps(s: PhotoSet) -> dict[str, bytes]:
    """file name -> bytes, for exactly the set's maps."""
    wanted = [f for _, f, _ in s.files]
    if isinstance(s.download, str):  # one zip
        with zipfile.ZipFile(io.BytesIO(_get(s.download))) as z:
            members = {Path(i.filename).name: i for i in z.infolist() if not i.is_dir()}
            missing = [f for f in wanted if f not in members]
            if missing:
                raise RuntimeError(f"{s.id}: the zip lacks {missing}; it holds {sorted(members)}")
            for f in wanted:
                if members[f].file_size > MAX_BYTES:
                    raise RuntimeError(f"{s.id}/{f}: {members[f].file_size} bytes uncompressed")
            return {f: z.read(members[f]) for f in wanted}
    return {f: _get(url) for f, url in zip(wanted, s.download)}


def fetch(s: PhotoSet, pin: bool) -> str:
    d = TEXTURES_DIR / s.id
    if s.present() and all(hashlib.sha256((d / f).read_bytes()).hexdigest() == p for _, f, p in s.files):
        return "present"
    data = _maps(s)
    hashes = {f: hashlib.sha256(b).hexdigest() for f, b in data.items()}
    bad = [f for r, f, p in s.files if hashes[f] != p]
    if bad and not pin:
        raise RuntimeError(f"{s.id}: {bad} do not match their pins in photos.py: " + json.dumps(hashes))
    d.mkdir(parents=True, exist_ok=True)
    for f, b in data.items():
        (d / f).write_bytes(b)
    (d / "SOURCE.json").write_text(json.dumps({
        "set": s.id, "source": s.source, "asset": s.asset, "page": s.page, "licence": s.licence,
        "download": s.download, "fetched": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sha256": hashes}, indent=2))
    if pin:
        print(f"    _{'acg' if s.source == 'ambientcg' else 'ph'}(\"{s.asset}\", "
              + json.dumps({r: hashes[f] for r, f, _ in s.files}) + "),")
    return "fetched"


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--pin", action="store_true", help="keep maps that match no pin, and print their pins")
    p.add_argument("sets", nargs="*", help="set ids (default: all)")
    args = p.parse_args(argv)
    for sid in args.sets or list(SETS):
        print(f"{sid}: {fetch(SETS[sid], args.pin)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
