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


def _semi(west_id=1, east_id=2, west_eave=5.0, east_eave=5.0, kind="house", east_shape="gabled"):
    """Two halves of a semi sharing a wall at x = 48, and a roof for each."""
    west = Way(west_id, {"building": kind}, [(40, 40), (48, 40), (48, 49), (40, 49), (40, 40)])
    east = Way(east_id, {"building": kind}, [(48, 40), (56, 40), (56, 49), (48, 49), (48, 40)])
    roof = {west_id: roofs.Roof("gabled", 30.0, west_eave, 3.0, "lidar"),
            east_id: roofs.Roof(east_shape, 30.0, east_eave, 3.0 if east_shape != "flat" else 0.0, "lidar")}
    return [west, east], lambda w: roof[w.id]


def _ids_picking(*materials):
    """Way ids whose D39 pick is each material in turn (the halves of a semi that chose apart)."""
    ids, i = [], 1
    for m in materials:
        while meshes._pick(Way(i, {}, []), 7, meshes.ROOF_MIX) != m:
            i += 1
        ids.append(i)
        i += 1
    return ids


def test_the_halves_of_a_semi_take_one_roof():
    """#63 (owner): each half picked its own material, so a semi could be half clay and half slate (Trefoil Way 59
    and 61). Now one draw for the pair, from its lower id."""
    a, b = _ids_picking("roof_clay", "roof_slate")
    ways, roof_of = _semi(a, b)
    alone = {w.id: meshes.roof_choice(w, roof_of(w))[0] for w in ways}
    assert alone[a] != alone[b]
    assert meshes.mismatched_pairs(ways, roof_of, alone) == {"touching": 1, "touching_mismatched": 1, "pairs": 1,
                                                              "mismatched": 1}
    got = meshes.roof_choices(ways, roof_of)
    assert got[a] == got[b] == ("roof_clay", "default")
    assert meshes.mismatched_pairs(ways, roof_of, {k: m for k, (m, _) in got.items()})["touching_mismatched"] == 0


def test_a_semi_with_an_extension_on_one_half_is_still_one_roof():
    """Review of #63: a complex roof's eave is its lowest wing's, a flat rear extension's (29/31 London Road: 3.18 m
    against 5.33 m, ridges 10.1 and 10.9 m); the ridges say they are one roof."""
    a, b = _ids_picking("roof_clay", "roof_slate")
    ways, roof_of = _semi(a, b, west_eave=3.2, east_eave=5.3)
    roof = {a: roofs.Roof("complex", 30.0, 3.2, 6.9, "lidar"), b: roofs.Roof("gabled", 30.0, 5.3, 5.6, "lidar")}
    assert len({m for m, _ in meshes.roof_choices(ways, lambda w: roof[w.id]).values()}) == 1


def test_a_photo_reading_on_one_half_colours_both():
    a, b = _ids_picking("roof_clay", "roof_clay")
    ways, roof_of = _semi(a, b)
    got = meshes.roof_choices(ways, roof_of, {b: aerial.Seen("roof_slate", -0.06, 90, 1.0)})
    assert got[a] == ("roof_slate", "pair") and got[b] == ("roof_slate", "photo")


def test_a_plain_tiles_tag_follows_a_neighbours_photo_reading():
    """D35's order for one building: a photo reading colours a plain tiles tag; for a pair as well."""
    ways, roof_of = _semi()
    ways[0].tags["roof:material"] = "roof_tiles"
    got = meshes.roof_choices(ways, roof_of, {2: aerial.Seen("roof_slate", -0.04, 90, 1.0)})
    assert got == {1: ("roof_slate", "pair"), 2: ("roof_slate", "photo")}
    assert meshes.roof_choices(ways, roof_of) == {1: ("roof_clay", "tags"), 2: ("roof_clay", "pair")}


def test_building_meshes_draw_the_pairs_material():
    """The build hands building_meshes the matched choices: a way draws its choice, not its own pick."""
    from test_pipeline import flat, make_region
    region = make_region()
    surface = meshes.TerrainSurface(region, flat())
    (a,) = _ids_picking("roof_clay")
    way = Way(a, {"building": "house"}, [(40, 40), (50, 40), (50, 48), (40, 48), (40, 40)])
    names = {m.visual.material.name for m in
             meshes.building_meshes([way], region, surface, choices={a: ("roof_slate", "pair")})}
    assert "M_roof_slate" in names and "M_roof_clay" not in names


def test_halves_the_photo_reads_apart_take_the_clearer_reading():
    """Halves read apart are nearly all a reading by the clay line beside a clear one (new-town 454072511: 0.034
    and 0.006): the clearer wins, and a tag beats any reading."""
    ways, roof_of = _semi()
    seen = {1: aerial.Seen("roof_slate", 0.002, 78, 1.0), 2: aerial.Seen("roof_clay", 0.033, 68, 1.0)}
    got = meshes.roof_choices(ways, roof_of, seen)
    assert got[1] == ("roof_clay", "pair") and got[2] == ("roof_clay", "photo")
    seen = {1: aerial.Seen("roof_slate", -0.04, 90, 1.0), 2: aerial.Seen("roof_clay", 0.015, 80, 1.0)}
    assert {m for m, _ in meshes.roof_choices(ways, roof_of, seen).values()} == {"roof_slate"}
    ways[1].tags["roof:material"] = "clay"
    assert meshes.roof_choices(ways, roof_of, seen) == {1: ("roof_clay", "pair"), 2: ("roof_clay", "tags")}


def test_a_bungalow_against_a_house_or_a_flat_roofed_half_is_not_a_pair():
    a, b = _ids_picking("roof_clay", "roof_slate")
    for kw in ({"east_eave": 2.6}, {"east_shape": "flat"}, {"kind": "retail"}):
        ways, roof_of = _semi(a, b, **kw)
        assert meshes.roof_pairs(ways, roof_of) == []
        got = meshes.roof_choices(ways, roof_of)
        assert got == {w.id: meshes.roof_choice(w, roof_of(w)) for w in ways}


def test_a_row_of_shops_is_not_one_roof():
    """Review of #63: the High Street's frontages are building=yes under 200 m^2, which roofs._is_house counts as
    houses, and were matched (51-63 High Street, seven shops, all slate). A shop point inside, a shop or amenity tag,
    or a name on a building=yes keeps a frontage out."""
    a, b = _ids_picking("roof_clay", "roof_slate")
    for tags, shops in (({}, frozenset({b})), ({"shop": "bakery"}, frozenset()), ({"amenity": "bank"}, frozenset()),
                        ({"name": "Star of Bengal"}, frozenset())):
        ways, roof_of = _semi(a, b, kind="yes")
        ways[1].tags.update(tags)
        assert meshes.roof_pairs(ways, roof_of, shops) == []
        assert meshes.roof_choices(ways, roof_of, shops=shops)[a][0] != meshes.roof_choices(ways, roof_of,
                                                                                             shops=shops)[b][0]
    ways, roof_of = _semi(a, b, kind="yes")  # two small unnamed building=yes: houses, as roofs._is_house says
    assert len(meshes.roof_pairs(ways, roof_of)) == 1


def test_a_row_across_a_seam_is_found_and_matched_from_both_sides():
    """#69: a terrace of four across a seam at x = 52, two houses drawn by each region (D21). Each region finds the
    other's houses in the row (seam_neighbours), as far as its data reach, and, choosing over the whole row, both
    choose one material; alone each half drew its own. A shop, or a house beyond the reach, is not followed."""
    ids = _ids_picking("roof_clay", "roof_slate", "roof_slate", "roof_clay")
    row = [Way(i, {"building": "terrace"}, [(40 + 6 * k, 40), (46 + 6 * k, 40), (46 + 6 * k, 49), (40 + 6 * k, 49),
                                            (40 + 6 * k, 40)]) for k, i in enumerate(ids)]
    roof = roofs.Roof("gabled", 30.0, 5.0, 3.0, "lidar")
    roof_of = lambda w: roof  # noqa: E731
    reach = box(0, 0, 100, 100)
    west, east = row[:2], row[2:]
    assert meshes.seam_neighbours(west, east, reach) == east
    assert meshes.seam_neighbours(east, west, reach) == west
    from_west = meshes.roof_choices(west + meshes.seam_neighbours(west, east, reach), roof_of)
    from_east = meshes.roof_choices(east + meshes.seam_neighbours(east, west, reach), roof_of)
    assert from_west == from_east and len({m for m, _ in from_west.values()}) == 1
    assert len({meshes.roof_choices(west, roof_of)[w.id][0] for w in west}
               | {meshes.roof_choices(east, roof_of)[w.id][0] for w in east}) == 2  # alone: apart
    assert meshes.seam_neighbours(west, east, box(0, 0, 60, 100)) == east[:1]  # the last one lies beyond
    east[0].tags["shop"] = "bakery"
    assert meshes.seam_neighbours(west, east, reach) == []  # the row is not followed through a shop


def test_a_reading_is_as_clear_as_it_is_far_towards_its_sides_mode():
    """Review of #63: raw distance from the clay line favoured slate (the modes lie 0.063 below it and 0.017 above):
    a reading at the brown mode lost to a weak grey one. A pale roof is no tile (D35): the least clear."""
    reading = lambda warmth, v=80: aerial.Seen("", warmth, v, 1.0)  # noqa: E731
    assert meshes._clarity(reading(meshes.BROWN_MODE)) == pytest.approx(1.0)
    assert meshes._clarity(reading(meshes.GREY_MODE)) == pytest.approx(1.0)
    assert meshes._clarity(reading(0.0254)) > meshes._clarity(reading(-0.0219))  # new-town 454490348, 453815180
    assert meshes._clarity(reading(0.05, v=150)) == 0.0


def test_a_terrace_takes_one_roof():
    ids = _ids_picking("roof_clay", "roof_slate", "roof_slate", "roof_clay")
    ways = [Way(i, {"building": "terrace"}, [(40 + 6 * k, 40), (46 + 6 * k, 40), (46 + 6 * k, 49), (40 + 6 * k, 49),
                                             (40 + 6 * k, 40)]) for k, i in enumerate(ids)]
    roof = roofs.Roof("gabled", 30.0, 5.0, 3.0, "lidar")
    assert len({m for m, _ in meshes.roof_choices(ways, lambda w: roof).values()}) == 1


@regions.needs("ridgewood")
def test_trefoil_way_59_and_61_take_one_roof():
    """#63: the unreal lane's check of 20cd5dd showed Trefoil Way 59 (clay) and 61 (slate) as one semi of two roofs.
    In ridgewood every pair of houses sharing a roof now takes one material; alone, some halves chose apart."""
    pairs = regions.manifest("ridgewood")["counts"]["roof_pairs"]
    assert pairs["mismatched_alone"] > 0 and pairs["mismatched"] == 0
    assert pairs["touching_mismatched"] <= 0.1 * pairs["touching_mismatched_alone"]  # not just the rule's own pairs
    spec = importlib.util.spec_from_file_location("roof_report", Path(__file__).resolve().parents[1] / "tools"
                                                  / "roof_report.py")
    roof_report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roof_report)
    _, dtm, dsm, ways = roof_report.region_buildings("ridgewood")
    unseen = roof_report.UNSEEN["ridgewood"]
    pair = {1160659300, 1082551501}  # 59 and 61
    near = [w for w in ways if any(w.polygon().distance(v.polygon()) < 30 for v in ways if v.id in pair)]
    fitted = {w.id: roofs.fit_roof(w, dtm, dsm, w.id not in unseen) or roofs.default_roof(w, 0.0) for w in near}
    roof_of = lambda w: fitted[w.id]  # noqa: E731
    got = meshes.roof_choices(near, roof_of)
    assert any(pair <= {w.id for w in g} for g in meshes.roof_pairs(near, roof_of))
    assert got[1160659300][0] == got[1082551501][0]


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
