"""Roof materials from the 2009 aerial photos (D35): tools/aerial_photos.py crops, vuckfield/aerial.py reads."""
import importlib.util
import json
import os
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import Polygon, box

from vuckfield import aerial, meshes, roofs, sources
from vuckfield.osm import Way
from vuckfield.region import Region

import regions  # tests/regions.py: real-data tests need locally built regions (D17)

TOOLS = Path(__file__).resolve().parents[1] / "tools"


def _tool(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HAZE = np.array(aerial.HAZE_2009)     # what the 2009 photos add to every pixel (blue haze)
CLAY = np.array([95.0, 62.0, 48.0])   # haze removed, sunlit
SLATE = np.array([66.0, 72.0, 84.0])
GRASS = np.array([71.0, 82.0, 54.0])


def _roof(colour, n=400, shade=0.5, seed=0):
    """Pixels of a roof (haze removed): half sunlit, half the shaded slope at `shade` of the light, with noise."""
    rng = np.random.default_rng(seed)
    px = np.repeat(np.asarray(colour, float)[None], n, axis=0)
    px[n // 2:] *= shade
    return np.clip(px + rng.normal(0, 3, px.shape), 1, None)


def test_classify_warm_is_clay_grey_is_slate():
    assert aerial.classify(_roof(CLAY)).material == "roof_clay"
    assert aerial.classify(_roof(SLATE)).material == "roof_slate"
    assert aerial.classify(_roof((70, 70, 70))).material == "roof_slate"  # neutral grey: concrete tiles


def test_classify_reads_the_sunlit_half_not_the_shade():
    """A clay roof whose shaded slope is dark and blue (lit by the sky) is still clay."""
    px = _roof(CLAY)
    px[200:] = np.array([22.0, 24.0, 34.0])
    assert aerial.classify(px).material == "roof_clay"


def test_classify_pale_roofs_are_not_clay():
    assert aerial.classify(_roof((200, 190, 170), shade=1.0)).material == "roof_slate"


def test_classify_gives_up_on_vegetation_and_shade():
    """A garden where the building stood only after 2009, an evergreen over the roof, a roof in deep shade."""
    garden = np.vstack([_roof(GRASS, 300, shade=1.0), _roof(CLAY, 100)])
    assert aerial.classify(garden) is None
    assert aerial.classify(_roof(CLAY, shade=1.0) * 0.15) is None
    assert aerial.classify(_roof(CLAY, n=10)) is None


def _photo(roofs_at: dict, res=0.25, size=40.0, cover_east_of=None):
    """A synthetic hazy photo over (0, 0)-(size, size) BNG: grass, the given roof rectangles, a few deep shadows."""
    n = int(size / res)
    img = np.repeat(np.repeat(GRASS[:, None, None], n, 1), n, 2)
    yy, xx = np.mgrid[0:n, 0:n]
    e, north = (xx + 0.5) * res, size - (yy + 0.5) * res
    for (x0, y0, x1, y1), colour in roofs_at.items():
        img[:, (e > x0) & (e < x1) & (north > y0) & (north < y1)] = np.asarray(colour, float)[:, None]
    img[:, :12, :12] = 0  # the darkest pixels in a photo are deep shadow: they set the haze
    rgb = np.clip(img + HAZE[:, None, None], 0, 255).astype(np.uint8)
    covered = np.ones((n, n), bool) if cover_east_of is None else e < cover_east_of
    return aerial.Photo(rgb, covered, west=0.0, north=size, res=res)


def test_photo_removes_the_haze_and_reads_each_footprint():
    photo = _photo({(5, 5, 15, 13): CLAY, (20, 5, 30, 13): SLATE})
    assert aerial.haze_of(photo.rgb, photo.covered) == pytest.approx(HAZE, abs=1)  # how HAZE_2009 was measured
    assert aerial.roof_seen(photo, box(5, 5, 15, 13)).material == "roof_clay"
    assert aerial.roof_seen(photo, box(20, 5, 30, 13)).material == "roof_slate"
    assert aerial.roof_seen(photo, box(5, 20, 15, 28)) is None   # an outline over the lawn: no roof in 2009
    assert aerial.roof_seen(None, box(5, 5, 15, 13)) is None     # no photo for the region


EARTH = np.array([88.0, 66.0, 50.0])   # a ploughed field in January, haze removed: as warm as clay tiles


def test_a_clay_reading_the_colour_of_the_bare_ground_round_it_is_no_roof():
    """#59: ridgewood's estate was a field in 2009; each outline there read as clay, the colour of the earth. With
    the outlines round it known, a clay reading like the ground round it gets no answer; a roof among lawns, paving
    or other clay roofs (left out of the ground) keeps it."""
    field = _photo({(0, 0, 40, 40): EARTH})
    plot = box(15, 15, 25, 23)
    assert aerial.roof_seen(field, plot).material == "roof_clay"           # not checked against the ground
    assert aerial.roof_seen(field, plot, [plot]) is None
    terrace = [box(5, 15, 15, 23), box(15, 15, 25, 23), box(25, 15, 35, 23)]
    photo = _photo({b.bounds: CLAY for b in terrace})
    assert aerial.roof_seen(photo, terrace[1], terrace).material == "roof_clay"   # grass round it
    paved = _photo({(0, 0, 40, 40): (70.0, 70.0, 72.0), terrace[1].bounds: CLAY})
    assert aerial.roof_seen(paved, terrace[1], [terrace[1]]).material == "roof_clay"
    other = box(8, 26, 16, 33)
    seen = aerial.roofs_seen(field, {1: plot, 2: other}, [plot, other])
    assert seen == {}
    edge = _photo({(0, 0, 40, 40): EARTH}, cover_east_of=27.0)  # the flight's edge cuts the ground round it
    assert aerial.roof_seen(edge, plot, [plot]) is None
    shed = _photo({plot.bounds: CLAY, (26, 15, 28, 23): CLAY})  # a lawn round it, and an unmapped clay shed
    assert aerial.roof_seen(shed, plot, [plot]).material == "roof_clay"


def test_photo_without_cover_gives_no_answer():
    photo = _photo({(5, 5, 15, 13): CLAY}, cover_east_of=10.0)
    assert aerial.roof_seen(photo, box(5, 5, 15, 13)) is None    # half outside the flight
    assert aerial.roof_seen(photo, box(35, 35, 45, 45)) is None  # past the edge of the crop
    assert aerial.roof_seen(photo, box(5, 5, 6, 6)) is None      # nothing left inside the inset


def test_roof_choice_order():
    """Flat roofs are felt; a tag that fixes the colour wins; then the photo; then a plain tiles tag; then a pick."""
    seen_clay = aerial.Seen("roof_clay", 0.05, 80, 1.0)
    seen_slate = aerial.Seen("roof_slate", -0.06, 90, 1.0)
    sq = [(0, 0), (10, 0), (10, 8), (0, 8), (0, 0)]
    gable, flat_roof = roofs.Roof("gabled", 5.0, 3.0, 0.0, "lidar"), roofs.Roof("flat", 5.0, 0.0, 0.0, "lidar")
    way = lambda **tags: Way(7, {"building": "house", **tags}, sq)  # noqa: E731
    assert meshes.roof_choice(way(), flat_roof, seen_clay) == ("roof_felt", "flat")
    assert meshes.roof_choice(way(**{"roof:material": "slate"}), gable, seen_clay) == ("roof_slate", "tags")
    assert meshes.roof_choice(way(**{"roof:material": "clay"}), gable, seen_slate) == ("roof_clay", "tags")
    assert meshes.roof_choice(way(**{"roof:material": "roof_tiles"}), gable, seen_slate) == ("roof_slate", "photo")
    assert meshes.roof_choice(way(**{"roof:material": "roof_tiles"}), gable) == ("roof_clay", "tags")
    assert meshes.roof_choice(way(), gable, seen_slate) == ("roof_slate", "photo")
    assert meshes.roof_choice(way(), gable)[1] == "default"


def test_building_meshes_draw_the_roof_seen():
    from test_pipeline import flat, make_region
    region = make_region()
    surface = meshes.TerrainSurface(region, flat())
    way = Way(1, {"building": "house"}, [(40, 40), (50, 40), (50, 48), (40, 48), (40, 40)])
    for material in ("roof_clay", "roof_slate"):
        seen = {1: aerial.Seen(material, 0.0, 80, 1.0)}
        names = {m.visual.material.name for m in meshes.building_meshes([way], region, surface, seen=seen)}
        assert f"M_{material}" in names and {"M_roof_clay", "M_roof_slate"} - {f"M_{material}"} - names


def test_os_tile_names_match_the_ea_zips():
    tool = _tool("aerial_photos")
    assert tool.os_tile(545001, 115001) == "TQ4515"   # TQ41ne
    assert tool.os_tile(547500, 120430) == "TQ4520"   # TQ42se
    assert tool.os_tile(325000, 673000) == "NT2570"
    assert tool.tiles(Region.load("nursery-lane")) == ["TQ4515", "TQ4520"]  # it straddles N 120000


def test_crop_masks_the_flight_edge(tmp_path):
    """The ECWs are black outside the flight, with near-black specks along its edge: the crop's mask keeps only
    photo, and the pipeline reads it back as coverage."""
    tool = _tool("aerial_photos")
    n = 200
    rng = np.random.default_rng(3)
    rgba = np.zeros((4, n, n), np.uint8)
    rgba[:3, :, :120] = rng.integers(60, 200, (3, n, 120))
    rgba[:3, :, 120:124] = rng.integers(0, 6, (3, n, 4))  # the ECW's blurred edge
    for r, c in rng.integers((0, 130), (n - 2, n - 2), (40, 2)):  # brighter specks out in the black
        rgba[:3, r:r + 2, c:c + 2] = 40
    rgba[3] = 255
    src = tmp_path / "warped.tif"
    with rasterio.open(src, "w", driver="GTiff", width=n, height=n, count=4, dtype="uint8", crs="EPSG:27700",
                       transform=from_origin(547000, 120050, 0.25, 0.25)) as ds:
        ds.write(rgba)
    out = tmp_path / sources.AERIAL_FILE
    assert tool.finish(src, out)
    photo = aerial.Photo.from_geotiff(out)
    assert photo.rgb.shape == (3, n, n) and photo.res == 0.25
    assert photo.covered[:, :110].all() and not photo.covered[:, 118:].any()
    assert aerial.load(tmp_path) is not None and aerial.load(tmp_path / "nowhere") is None
    w, s, e, n = photo.bounds
    assert aerial.load(tmp_path, (w + 5, s + 5, e - 5, n - 5)) is not None
    with pytest.raises(ValueError, match="aerial_photos.py"):  # the region grew past its crop: remake it
        aerial.load(tmp_path, (w + 5, s + 5, e + 5, n - 5))


EYE = json.loads((Path(__file__).resolve().parent / "fixtures" / "aerial_roofs_by_eye.json").read_text())


def _need_crop(rid):
    """CI's seed carries the crops (D35): there a missing one is a stale seed, not a reason to skip."""
    if not (Region.load(rid).cache_dir / sources.AERIAL_FILE).exists():
        msg = f"{rid}: no aerial photo crop (python tools/aerial_photos.py, where QGIS is installed)"
        if os.environ.get("VUCKFIELD_OFFLINE") == "1":
            pytest.fail(msg + "; refresh the CI seed: python tools/publish_source_data.py")
        pytest.skip(msg)


@regions.needs("nursery-lane", "new-town", "town-centre")
def test_roofs_seen_agree_with_the_eye():
    """96 roofs judged by eye at 10 cm (tests/fixtures/aerial_roofs_by_eye.json): where the eye could tell clay from
    slate, the photo's answer agrees on at least 85 % in each sample (2026-12-07: 37/39 tuning, 40/42 held out);
    outlines that were lawn in 2009 get no answer."""
    region_buildings = _tool("roof_report").region_buildings
    seen = {}
    for rid in ("nursery-lane", "new-town", "town-centre"):
        _need_crop(rid)
        region, _, _, ws = region_buildings(rid)
        polys = {w.id: w.polygon() for w in ws}  # as the build reads them, the ground round each checked (#59)
        got = aerial.roofs_seen(aerial.load(region.cache_dir), polys, list(polys.values()))
        seen.update({f"{rid}/{k}": s for k, s in got.items()})
    for sample in ("tuning", "held_out"):
        clear = {k: v for k, v in EYE[sample].items() if v in ("clay", "slate")}
        answered = {k: seen[k].material[len("roof_"):] for k in clear if k in seen}
        agree = sum(answered[k] == clear[k] for k in answered)
        assert len(answered) >= 0.9 * len(clear) and agree >= 0.85 * len(answered), (sample, agree, len(answered))
    # Outlines over a lawn in 2009 (garden buildings mapped since, or under an evergreen): no answer, the default
    for k in EYE["no_roof"]:
        assert k not in seen, k


@regions.needs("ridgewood")
def test_ridgewoods_new_estate_takes_no_colour_from_the_2009_field():
    """#59: the Lewes Road estate was a field in the 2009 photo; 44 of ridgewood's 46 photo colours were clay read
    from its earth. Few photo colours remain, and the estate's houses take the default mix."""
    _need_crop("ridgewood")
    counts = regions.manifest("ridgewood")["counts"]
    assert counts["roof_material_sources"].get("photo", 0) <= 3  # two old buildings; one estate house (Trefoil Way 5)


@regions.needs("new-town")
def test_new_town_roofs_come_from_the_photo():
    _need_crop("new-town")
    counts = regions.manifest("new-town")["counts"]
    assert counts["roof_material_sources"].get("photo", 0) >= 300  # 2026-12-07: ~400 of 600
    assert sum(counts["roof_materials"].values()) == counts["buildings"]


def test_roofs_the_photo_misses_follow_its_mix():
    """#34 (owner, D39): unseen pitched roofs are 45 % clay, as the photo saw (42 %), not 70 %."""
    assert meshes.ROOF_MIX == [(45, "roof_clay"), (100, "roof_slate")]
    gable = roofs.Roof("gabled", 5.0, 3.0, 2.0, "lidar")
    picks = [meshes.roof_choice(Way(i, {"building": "house"}, [(0, 0), (9, 0), (9, 7), (0, 7), (0, 0)]), gable)
             for i in range(1, 4001)]
    assert {src for _, src in picks} == {"default"}
    assert sum(m == "roof_clay" for m, _ in picks) / len(picks) == pytest.approx(0.45, abs=0.02)
