import importlib.util
import json
import tarfile
from pathlib import Path

import pytest

from vuckfield import sources

_spec = importlib.util.spec_from_file_location(
    "publish_source_data", Path(__file__).resolve().parents[1] / "tools" / "publish_source_data.py")
pub = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pub)


def fake_repo(tmp_path, regions=("a", "b"), skip=()):
    rdir, cdir = tmp_path / "regions", tmp_path / "cache"
    rdir.mkdir()
    for r in regions:
        (rdir / f"{r}.json").write_text(json.dumps({"bbox_bng": {"min_e": 0, "min_n": 0, "max_e": 1, "max_n": 1}}))
        (cdir / r).mkdir(parents=True)
        for name in sources.CACHE_FILES:
            if f"{r}/{name}" not in skip:
                (cdir / r / name).write_bytes(f"{r}-{name}".encode())
    return rdir, cdir


def test_pack_holds_every_region_file_with_checksums_and_licences(tmp_path):
    rdir, cdir = fake_repo(tmp_path)
    out = tmp_path / "seed.tar.gz"
    index = pub.pack(out, cdir, rdir)
    with tarfile.open(out) as tar:
        names = set(tar.getnames())
        notice = tar.extractfile("data/cache/NOTICE.txt").read().decode()
    expected = {f"data/cache/{r}/{n}" for r in ("a", "b") for n in sources.CACHE_FILES}
    assert expected | {"data/cache/SOURCE_DATA.json", "data/cache/NOTICE.txt"} == names
    assert set(index["regions"]["a"]["sha256"]) == set(sources.CACHE_FILES)
    assert "Open Database Licence" in notice and "Open Government Licence" in notice


def test_pack_refuses_an_incomplete_cache(tmp_path):
    rdir, cdir = fake_repo(tmp_path, skip=("b/dsm_fz_1m.tif",))
    with pytest.raises(SystemExit, match="b/dsm_fz_1m.tif"):
        pub.pack(tmp_path / "seed.tar.gz", cdir, rdir)


def test_offline_mode_refuses_to_download(tmp_path, monkeypatch):
    monkeypatch.setenv("VUCKFIELD_OFFLINE", "1")
    with pytest.raises(RuntimeError, match="refresh the CI seed"):
        sources._download("https://example.invalid", {}, tmp_path / "x.tif")


def test_pack_carries_the_aerial_photo_crops_where_made(tmp_path):
    """Optional files (D35) go in for the regions that have them; a region without one is not incomplete."""
    rdir, cdir = fake_repo(tmp_path)
    (cdir / "a" / sources.AERIAL_FILE).write_bytes(b"photo")
    out = tmp_path / "seed.tar.gz"
    index = pub.pack(out, cdir, rdir)
    with tarfile.open(out) as tar:
        names = set(tar.getnames())
        notice = tar.extractfile("data/cache/NOTICE.txt").read().decode()
    assert f"data/cache/a/{sources.AERIAL_FILE}" in names and f"data/cache/b/{sources.AERIAL_FILE}" not in names
    assert sources.AERIAL_FILE in index["regions"]["a"]["sha256"]
    assert "Aerial Photography" in notice


def test_pack_carries_the_point_classes_where_made(tmp_path):
    """The point classes (D44) are optional like the photo crops: in the seed where made, attributed."""
    rdir, cdir = fake_repo(tmp_path)
    (cdir / "b" / sources.POINT_CLASSES_FILE).write_bytes(b"classes")
    out = tmp_path / "seed.tar.gz"
    index = pub.pack(out, cdir, rdir)
    with tarfile.open(out) as tar:
        names = set(tar.getnames())
        notice = tar.extractfile("data/cache/NOTICE.txt").read().decode()
    assert f"data/cache/b/{sources.POINT_CLASSES_FILE}" in names and f"data/cache/a/{sources.POINT_CLASSES_FILE}" not in names
    assert sources.POINT_CLASSES_FILE in index["regions"]["b"]["sha256"]
    assert "point cloud 2020" in notice


def test_pack_carries_the_vegetation_tops_where_made(tmp_path):
    """#158: the vegetation's tops (hedges.py's input) go in the seed where made, attributed, as the point tops do."""
    rdir, cdir = fake_repo(tmp_path)
    (cdir / "a" / sources.VEG_TOPS_FILE).write_bytes(b"vegetation")
    out = tmp_path / "seed.tar.gz"
    index = pub.pack(out, cdir, rdir)
    with tarfile.open(out) as tar:
        names = set(tar.getnames())
        notice = tar.extractfile("data/cache/NOTICE.txt").read().decode()
    assert f"data/cache/a/{sources.VEG_TOPS_FILE}" in names and f"data/cache/b/{sources.VEG_TOPS_FILE}" not in names
    assert sources.VEG_TOPS_FILE in index["regions"]["a"]["sha256"]
    assert f"{sources.VEG_TOPS_FILE}, where present) per 0.5 m cell the highest return classed\nas vegetation" in notice
