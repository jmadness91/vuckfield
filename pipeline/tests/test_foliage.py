"""#158: the crown cards' textures laid from photographed leaves (textures.LEAVES, NEEDLES; photos.cutouts)."""
import hashlib
import io
import json
import struct

import numpy as np
import pytest
import trimesh
from PIL import Image

from vuckfield import glb, meshes, photos, textures


def _atlas(d, name, pieces, size=(300, 260)):
    """A photographed leaf set: white ground, each piece an ellipse (centre, half-axes along columns and rows), its
    tip half red and its stalk half blue (`tip`: the direction from stalk to tip, (row, column) steps); plus a speck."""
    h, w = size
    yy, xx = np.mgrid[0:h, 0:w] + 0.5
    colour = np.full((h, w, 3), 250.0)
    opacity = np.zeros((h, w))
    for (cy, cx), (ax, ay), tip in pieces:
        inside = ((xx - cx) / ax) ** 2 + ((yy - cy) / ay) ** 2 < 1
        toward = (yy - cy) * tip[0] + (xx - cx) * tip[1]  # > 0: the tip's half
        colour[inside & (toward > 0)] = (200, 40, 30)
        colour[inside & (toward <= 0)] = (30, 40, 200)
        opacity[inside] = 255
    opacity[5:7, 5:7] = 255  # a speck: under LEAF_MIN_SHARE
    paths = {"color": d / f"{name}_Color.jpg", "opacity": d / f"{name}_Opacity.jpg"}
    Image.fromarray(colour.astype(np.uint8)).save(paths["color"], quality=95)
    Image.fromarray(opacity.astype(np.uint8)).save(paths["opacity"], quality=95)
    return {r: hashlib.sha256(p.read_bytes()).hexdigest() for r, p in paths.items()}


# The cards' mean colour where opaque, linear: the procedural cards' before #158 (_leaves, and main's _needles at
# 2b2437b), what the Unreal checks have judged since #0024. Named here, not read from textures, so that moving
# textures.LEAVES_MEAN or NEEDLES_MEAN (or a procedural card's colours) fails.
LEAVES_MEAN = (0.036164, 0.104376, 0.015618)
NEEDLES_MEAN = (0.013687, 0.040613, 0.022266)

# As wide for their length as LeafSet024's (0.69-0.76): narrower fakes made the card test pass clumps that read as plates
# with the real leaves (rv158c).
BEECH = [((70, 60), (36, 50), (-1, 0)), ((160, 150), (32, 45), (-1, 0)), ((90, 225), (29, 40), (-1, 0))]
CYPRESS = [((60, 140), (105, 25), (0, -1)), ((180, 140), (100, 30), (0, -1))]  # lying down, tips at the left


@pytest.fixture
def leaf_sets(tmp_path, monkeypatch):
    sets = {}
    for asset, pieces in (("FakeLeaves", BEECH), ("FakeSprays", CYPRESS)):
        d = tmp_path / f"ambientcg-{asset}"
        d.mkdir()
        pins = _atlas(d, f"{asset}_2K-JPG", pieces)
        s = photos._acg(asset, pins, roles=photos.LEAF_ROLES)
        sets[s.id] = s
    monkeypatch.setattr(photos, "TEXTURES_DIR", tmp_path)
    monkeypatch.setattr(photos, "SETS", sets)
    kinds = dict(photos.KINDS)
    kinds["beech"] = photos.Kind("ambientcg-FakeLeaves", None, None, (0.4, 0.4), None, 0.8, False)
    kinds["cypress"] = photos.Kind("ambientcg-FakeSprays", None, None, (0.4, 0.4), None, 0.85, False)
    monkeypatch.setattr(photos, "KINDS", kinds)
    monkeypatch.setattr(textures, "FOLIAGE_PX", 384)
    textures.clear_caches()
    yield sets
    textures.clear_caches()


def test_the_leaf_sets_are_pinned_colour_and_cut_out_only():
    for sid in ("ambientcg-LeafSet024", "ambientcg-LeafSet019"):
        s = photos.SETS[sid]
        assert [r for r, _, _ in s.files] == list(photos.LEAF_ROLES) and all(len(p) == 64 for _, _, p in s.files)
        assert s.licence == "CC0 1.0" and s.page.endswith(s.asset)
    assert photos.KINDS["beech"].set_id == "ambientcg-LeafSet024"
    assert photos.KINDS["cypress"].set_id == "ambientcg-LeafSet019"
    assert {textures.FOLIAGE[m] for m in textures.LEAVES} == {"beech"} and textures.FOLIAGE[textures.NEEDLES] == "cypress"


@pytest.mark.parametrize("kind, pieces", [("beech", BEECH), ("cypress", CYPRESS)])
def test_cutouts_are_each_piece_turned_tip_up_with_its_colour_bled_round_it(leaf_sets, kind, pieces):
    cut = photos.cutouts(kind)
    assert len(cut) == len(pieces)  # the speck is not a piece
    for (rgb, a), (_, (ax, ay), tip) in zip(sorted(cut, key=lambda p: p[1].sum()),
                                              sorted(pieces, key=lambda p: p[1][0] * p[1][1])):
        long_, short = 2 * max(ax, ay), 2 * min(ax, ay)
        assert a.shape[0] == pytest.approx(long_ + 6, abs=6) and a.shape[1] == pytest.approx(short + 6, abs=6)
        solid = a > 0.5
        rows = np.nonzero(solid.any(axis=1))[0]
        top, bottom = rgb[rows[0]:rows[0] + 5][solid[rows[0]:rows[0] + 5]], rgb[rows[-1] - 4:rows[-1] + 1][
            solid[rows[-1] - 4:rows[-1] + 1]]
        assert top[:, 0].mean() > top[:, 2].mean() + 0.3      # the tip (red) at the top
        assert bottom[:, 2].mean() > bottom[:, 0].mean() + 0.3  # the stalk (blue) at the bottom
        assert (rgb[~solid] < 0.9).all()  # round it, the leaf's own colours: none of the photograph's white
        rim = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
        assert rim.max() == 0  # cut out whole: a clear rim round it, so its soft edge is not clipped at its box


def _texture(name):
    a = np.asarray(textures.image(name))
    assert a.shape == (textures.FOLIAGE_PX, textures.FOLIAGE_PX, 4)
    return a


def _mip(a: np.ndarray, size: int) -> np.ndarray:
    """A card's cut-out at the mip level `size` px across: its alpha box-filtered down a level at a time, as mips
    are made, then cut at 0.5, as glTF's MASK cuts it."""
    im = Image.fromarray(np.clip(np.round(a), 0, 255).astype(np.uint8), "RGBA")
    while im.width > size:
        im = im.resize((im.width // 2, im.height // 2), Image.Resampling.BOX)
    return np.asarray(im)[..., 3] > 127


def _pieces_and_holes(solid: np.ndarray) -> tuple[int, int]:
    """How many separate pieces a cut-out falls into, and how many holes (sky closed in by leaves) it has."""
    from scipy import ndimage
    _, pieces = ndimage.label(solid)
    sky, n = ndimage.label(~solid)
    rim = set(sky[0]) | set(sky[-1]) | set(sky[:, 0]) | set(sky[:, -1])
    return pieces, len(set(range(1, n + 1)) - rim)


@pytest.mark.parametrize("name", sorted(textures.LEAVES))
def test_a_leaf_card_keeps_sky_between_its_clumps_where_it_is_seen(leaf_sets, monkeypatch, name):
    """s13's preview: cards whose leaves filled their circle read at 10-40 m as flat plates (one piece with 0-4 holes
    in the 64 px mip). In the mip seen there (128 px of 1024: a card is 80-300 px on screen) a card's clumps keep sky
    between them: 10 pieces and 15 holes at least (s13's cards fall into a few pieces; the pieces catch them). No leaf
    reaches past the card's circle (none is cut by its edge); its colour is LEAVES_MEAN's."""
    monkeypatch.setattr(textures, "FOLIAGE_PX", 1024)
    assert textures.is_photo(name) and textures.source(name) == "ambientcg:FakeLeaves"
    a = _texture(name)
    px = textures.FOLIAGE_PX
    yy, xx = np.mgrid[0:px, 0:px] + 0.5
    outside = np.hypot(xx - px / 2, yy - px / 2) > px / 2
    assert a[outside, 3].max() == 0
    solid = a[..., 3] > 127
    assert 0.2 < solid.mean() < 0.6
    pieces, holes = _pieces_and_holes(_mip(a, px // 8))
    assert pieces >= 10 and holes >= 15, (pieces, holes)
    assert textures._opaque_mean(a) == pytest.approx(LEAVES_MEAN, rel=0.02)
    clear = a[..., 3] == 0
    leaf = {tuple(c) for c in a[solid, :3]}
    assert {tuple(c) for c in a[clear, :3]} <= leaf  # every clear pixel takes a leaf's colour: none black or white


def test_a_leaf_that_would_reach_past_the_cards_circle_is_left_out(leaf_sets, monkeypatch):
    """Leaves three times as long as a beech leaf, from twigs that stop where a beech leaf fits: the ones reaching past
    the circle are not drawn, the rest are."""
    laid = []
    lay = textures._lay
    monkeypatch.setattr(textures, "_lay", lambda c, p, at, ang, length, *r: laid.append(length) or lay(c, p, at, ang,
                                                                                                       length, *r))
    monkeypatch.setattr(textures, "BEECH_LEAF_M", tuple(3 * m for m in textures.BEECH_LEAF_M))
    a = textures._spray(textures.LEAVES["leaves_s"], 301)
    px = textures.FOLIAGE_PX
    yy, xx = np.mgrid[0:px, 0:px] + 0.5
    assert a[np.hypot(xx - px / 2, yy - px / 2) > px / 2, 3].max() == 0 and len(laid) > 50


@pytest.mark.parametrize("name", sorted(textures.LEAVES))
def test_leaves_are_laid_at_their_own_length_on_every_cards_size(leaf_sets, monkeypatch, name):
    """A leaf is BEECH_LEAF_M long on a card LEAVES[name] across: in pixels, its length times FOLIAGE_PX over that.
    Every leaf drawn (_lay) and the pieces it is drawn from (_pieces)."""
    laid, sized = [], []
    lay, pieces = textures._lay, textures._pieces
    monkeypatch.setattr(textures, "_lay", lambda c, p, at, ang, length, *r: laid.append(length) or lay(c, p, at, ang,
                                                                                                       length, *r))
    monkeypatch.setattr(textures, "_pieces", lambda kind, length: sized.append((kind, length)) or pieces(kind, length))
    textures._foliage(name)
    ppm = textures.FOLIAGE_PX / textures.LEAVES[name]
    lo, hi = (m * ppm for m in textures.BEECH_LEAF_M)
    assert len(laid) > 50 and lo - 1e-9 <= min(laid) and max(laid) <= hi + 1e-9
    assert np.ptp(laid) > 0.6 * (hi - lo)
    assert sized == [("beech", pytest.approx(np.mean(textures.BEECH_LEAF_M) * ppm))]


def test_a_needle_card_repeats_along_v_and_stays_inside_its_width(leaf_sets, monkeypatch):
    laid = []
    lay = textures._lay
    monkeypatch.setattr(textures, "_lay", lambda c, p, at, ang, length, *r: laid.append(length) or lay(c, p, at, ang,
                                                                                                       length, *r))
    a = _texture(textures.NEEDLES).astype(float)
    px = textures.FOLIAGE_PX
    assert textures.source(textures.NEEDLES) == "ambientcg:FakeSprays"
    margin = int(0.02 / textures.NEEDLE_SEG_M * px)
    assert a[:, :margin, 3].max() == 0 and a[:, -margin:, 3].max() == 0  # nothing cut by the card's long sides
    alpha = a[..., 3]
    step = np.abs(np.diff(alpha, axis=0)).mean(axis=1)  # how much each row differs from the next
    seam = np.abs(alpha[0] - alpha[-1]).mean()           # and the last from the first: it repeats along v
    assert seam <= 3 * np.median(step) + 1
    assert 0.25 < (alpha > 127).mean() < 0.8
    assert textures._opaque_mean(a) == pytest.approx(NEEDLES_MEAN, rel=0.02)
    ppm = px / textures.NEEDLE_SEG_M
    assert laid and max(laid) <= textures.CYPRESS_SPRAY_M[1] * ppm + 1e-9  # sprays at most their own length


def test_the_procedural_cards_keep_the_mean_colour_judged_since_0024():
    """The fallback cards (no leaf sets) at the means named above, as the photographic ones are pulled to them; the
    needle strip's colour is tuned to it (textures.NEEDLE_COLOUR), since it has more stem than main's fan."""
    assert textures._opaque_mean(textures._leaves()) == pytest.approx(LEAVES_MEAN, rel=0.005)
    assert textures._opaque_mean(textures._needles()) == pytest.approx(NEEDLES_MEAN, rel=0.005)
    assert textures.LEAVES_MEAN == pytest.approx(LEAVES_MEAN, rel=1e-4)
    assert textures.NEEDLES_MEAN == pytest.approx(NEEDLES_MEAN, rel=1e-4)


def test_without_the_leaf_sets_the_cards_are_procedural(tmp_path, monkeypatch):
    monkeypatch.setattr(photos, "TEXTURES_DIR", tmp_path)
    textures.clear_caches()
    try:
        for name in textures.FOLIAGE:
            assert not textures.is_photo(name) and textures.source(name) == "procedural"
            base, normal, orm = textures.maps(name)
            assert base.mode == "RGBA" and base.size == (textures.SIZE, textures.SIZE) and normal is None is orm
            assert textures.encoded(name, "base") is None
        # The needle card's v runs in metres (trees.conifer_crown), so it repeats several times along a card: a strip
        # as even along v as across a seam, inside the card's long sides.
        from test_pipeline import seam_breaks
        a = np.asarray(textures.image(textures.NEEDLES))
        assert a[:, :4, 3].max() == 0 and a[:, -4:, 3].max() == 0 and seam_breaks(textures.NEEDLES) == []
        share = (a[..., 3] > 127).reshape(8, -1).mean(axis=1)  # by eighths along v
        assert share.min() > 0.6 * share.mean() and share.max() < 1.4 * share.mean()
    finally:
        textures.clear_caches()


def _doc(data: bytes) -> dict:
    n = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20:20 + n])


def _image(data: bytes, doc: dict, i: int) -> bytes:
    n = struct.unpack("<I", data[12:16])[0]
    blob = data[20 + n + 8:]
    v = doc["bufferViews"][doc["images"][i]["bufferView"]]
    return blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]


@pytest.mark.parametrize("name", [*sorted(textures.LEAVES), textures.NEEDLES])
def test_a_foliage_card_is_stored_as_a_png_keeping_its_alpha_and_no_other_map(leaf_sets, name):
    data = textures.encoded(name, "base")
    assert data.startswith(glb.PNG)
    assert textures.encoded(name, "normal") is None and textures.encoded(name, "orm") is None
    made = np.asarray(textures._made(name)[0])
    assert np.array_equal(np.asarray(Image.open(io.BytesIO(data))), made)
    quad = trimesh.Trimesh([[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]], [[0, 1, 2], [0, 2, 3]], process=False)
    m = meshes._finish(quad, name, uv_m=np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float))
    out = glb.name_images(trimesh.Scene([m]).export(file_type="glb"))
    doc = _doc(out)
    (mat,) = doc["materials"]
    assert mat["alphaMode"] == "MASK" and mat["doubleSided"] and "normalTexture" not in mat
    (img,) = doc["images"]
    assert img["mimeType"] == "image/png" and img["name"] == f"T_{name}"
    stored = Image.open(io.BytesIO(_image(out, doc, 0)))
    assert stored.mode == "RGBA" and np.array_equal(np.asarray(stored), made)
    (tex,) = doc["textures"]
    s = doc["samplers"][tex["sampler"]]
    # a leaf card's spray never wraps (one a card); a needle card's strip only along it (v in metres)
    assert (s["wrapS"], s["wrapT"]) == (glb.CLAMP_TO_EDGE, glb.CLAMP_TO_EDGE if name in textures.LEAVES else glb.REPEAT)


@pytest.mark.parametrize("name", [*sorted(textures.LEAVES), textures.NEEDLES])
def test_a_photographic_card_has_no_seam_where_it_wraps(leaf_sets, name):
    """The seam rule every texture keeps (test_pipeline), on the cards laid from photographed leaves: a leaf card
    wraps nowhere (textures.ONE_TILE), a needle card along v, where its strip must run on unbroken."""
    from test_pipeline import seam_breaks
    assert textures.is_photo(name) and seam_breaks(name) == []


def test_the_disk_cache_keeps_a_foliage_card_as_its_png(leaf_sets, tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    monkeypatch.setattr(textures, "DISK_CACHE", cache)
    name = "leaves_m"
    made = np.asarray(textures._made(name)[0])
    textures.encoded.cache_clear()
    textures.maps.cache_clear()
    base, normal, orm = textures.maps(name)
    assert normal is None and orm is None and base.mode == "RGBA" and np.array_equal(np.asarray(base), made)
    (entry,) = cache.iterdir()
    assert entry.name == f"{name}-{textures.key(name)}.base.png" and entry.read_bytes().startswith(glb.PNG)
    old = cache / f"{name}-0123456789abcdef.base.png"
    old.write_bytes(b"old")
    entry.unlink()
    textures.encoded.cache_clear()
    textures.encoded(name, "base")
    assert sorted(p.name for p in cache.iterdir()) == [entry.name]  # another key's entry of the role goes


def test_foliage_is_made_the_same_every_time(leaf_sets):
    first = {n: textures.encoded(n, "base") for n in textures.FOLIAGE}
    textures.clear_caches()
    assert {n: textures.encoded(n, "base") for n in textures.FOLIAGE} == first
    assert len(set(first.values())) == len(first)  # each card its own
