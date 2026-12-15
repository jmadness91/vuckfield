"""The testing tools (#168, D168.1). vuckfield_ue.place's numbers, pure Python: the level frame and the National Grid,
bearings and the compass, the regions' boxes, the latitude-longitude fit, the landing search, what the overlay says,
what the copy key copies and the travel list; each against a source of its own where there is one (the pipeline's
offset_cm and bng_to_lonlat, pyproj, unreal/Scripts/cameras.py reading the copied view as a camera file). Then
vuckfield_ue.devtools under a fake unreal and a fake level (ground, a house, the river, a trunk, two landmarks, the
surround): what each hit is, landings that never stand in a house or the river, the keys, the console commands, the
overlay's panels, and the checks' selftest driven end to end."""
import importlib
import importlib.util
import json
import math
import re
import runpy
import shlex
import sys
import types
from pathlib import Path
from unittest import mock

import pytest
from pyproj import Geod

from test_ue_importer_flow import UE_PY, Vec, fake_unreal
from vuckfield.region import bng_to_lonlat
from vuckfield.world import offset_cm

ROOT = Path(__file__).resolve().parents[2]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


place = _load("vf_place", UE_PY / "vuckfield_ue" / "place.py")
cameras = _load("vf_cameras", ROOT / "unreal" / "Scripts" / "cameras.py")
WORLD_JSON = json.loads((ROOT / "world.json").read_text(encoding="utf-8"))
ORIGIN = (float(WORLD_JSON["origin_bng"]["e"]), float(WORLD_JSON["origin_bng"]["n"]))


def town():
    """place.World from the committed definitions (world.json, regions/*.json), laid out as the pipeline's manifests
    lay them out (build.py's coordinates, world.py's offset_cm): no build needed."""
    rms, entries = {}, []
    for rid in WORLD_JSON["regions"]:
        d = json.loads((ROOT / "regions" / f"{rid}.json").read_text(encoding="utf-8"))
        b, o = d["bbox_bng"], d["origin_bng"]
        lon, lat = bng_to_lonlat(o["e"], o["n"])
        rms[rid] = {"region": rid, "name": d["name"], "coordinates": {
            "origin_bng": o, "origin_wgs84": {"lat": round(lat, 7), "lon": round(lon, 7)},
            "extent_local_m": {"x_east": [b["min_e"] - o["e"], b["max_e"] - o["e"]],
                               "y_north": [b["min_n"] - o["n"], b["max_n"] - o["n"]]}}}
        entries.append({"id": rid, "name": d["name"], "offset_cm": offset_cm(o, WORLD_JSON["origin_bng"])})
    return place.World({"world": WORLD_JSON["id"], "origin_bng": WORLD_JSON["origin_bng"], "regions": entries}, rms)


def ground_cm(x, y):
    """The fake level's terrain (world-level cm): 1 cm up a metre east, half that a metre south."""
    return 5000.0 + x / 100.0 + y / 200.0


def tiny():
    """Two regions in the world level's frame: "a" (origin 100 m east and 50 m south of the world's) and "b" (200 m
    west), and one listed but not built. Street viewpoints stand on open ground in the fake level, at its height."""
    def vp(vid, x, y, origin, yaw, pitch=0.0, street=True, z=0.0):
        e, n = origin[0] + x / 100.0, origin[1] - y / 100.0
        return {"id": vid, "from_bng": [e, n], "street_level": street, "location_cm": [x, y, z],
                "rotation_deg": {"pitch": pitch, "yaw": yaw, "roll": 0.0}}

    oa, ob = (547500.0, 120700.0), (547200.0, 120750.0)
    a_views = [vp("high-st", 1000.0, -2000.0, oa, 30.0, -3.0), vp("seam-north", 2000.0, -4000.0, oa, 0.0),
               vp("over", 0.0, 0.0, oa, -90.0, -35.0, street=False, z=20000.0)]
    b_views = [vp("lane", -500.0, 1000.0, ob, -120.0)]
    for v, off in [(v, (10000.0, 5000.0)) for v in a_views] + [(v, (-20000.0, 0.0)) for v in b_views]:
        v["ground_m"] = ground_cm(v["location_cm"][0] + off[0], v["location_cm"][1] + off[1]) / 100.0
    a = {"region": "a", "name": "Alpha Road", "coordinates": {
        "origin_bng": {"e": oa[0], "n": oa[1]},
        "extent_local_m": {"x_east": [-100.0, 400.0], "y_north": [-300.0, 50.0]}},
        "player_start": {"location_cm": [500.0, 600.0, 5100.0], "yaw_deg": 45.0},
        "viewpoints": a_views,
        "landmarks": [{"id": "church", "name": "St Saviour", "local_m": {"x_east": 200.0, "y_north": -250.0}},
                      {"id": "chapel-1", "name": "Chapel", "local_m": {"x_east": 10.0, "y_north": 20.0}},
                      {"id": "chapel-2", "name": "Chapel", "local_m": {"x_east": 30.0, "y_north": 20.0}}]}
    b = {"region": "b", "name": "b", "coordinates": {
        "origin_bng": {"e": ob[0], "n": ob[1]},
        "extent_local_m": {"x_east": [-200.0, 199.0], "y_north": [-200.0, 0.0]}},
        "viewpoints": b_views}
    wm = {"world": "uckfield", "origin_bng": {"e": 547400, "n": 120750}, "regions": [
        {"id": "a", "name": "Alpha Road", "offset_cm": [10000.0, 5000.0, 0.0]},
        {"id": "b", "name": "b", "offset_cm": [-20000.0, 0.0, 0.0]},
        {"id": "gone", "name": "Not built", "offset_cm": [0.0, 0.0, 0.0]}]}
    return place.World(wm, {"a": a, "b": b})


# --- the level frame, bearings, the National Grid ---------------------------------------------------------------------

def test_the_level_frame_is_the_pipelines_and_the_camera_files():
    w = town()
    wf = w.world_frame()
    for rid in w.order:
        o = w.regions[rid]["coordinates"]["origin_bng"]
        assert wf.to_level(o["e"], o["n"]) == pytest.approx(w.offsets[rid][:2], abs=0.05)  # world.py's offset_cm
        assert w.frame(rid).to_level(o["e"], o["n"]) == (0.0, 0.0)
    for e, n in ((547312.3, 121534.7), (546000.0, 118000.5), (549999.9, 123456.1)):
        x, y = wf.to_level(e, n)
        assert [x, y] == pytest.approx(cameras.to_world_cm((e, n, 0.0), ORIGIN)[:2], abs=0.1)
        assert wf.to_bng(x, y) == pytest.approx((e, n), abs=1e-6)
    f = place.Frame(547500, 120430)
    assert f.to_level(547510, 120425) == pytest.approx((1000.0, 500.0))  # east +x, south +y (D2)


def test_bearings_and_yaws_agree_with_the_camera_files():
    assert [place.bearing(y) for y in (0, 90, -90, 180, -180, 45)] == [90, 180, 0, 270, 270, 135]
    for b in [i * 7.5 for i in range(-96, 97)]:
        yaw = place.yaw_of(b)
        assert -180.0 < yaw <= 180.0
        assert (yaw - cameras.bearing_yaw(b)) % 360.0 == pytest.approx(0.0, abs=1e-9) or \
            (yaw - cameras.bearing_yaw(b)) % 360.0 == pytest.approx(360.0, abs=1e-9)
        assert place.bearing(yaw) == pytest.approx(b % 360.0, abs=1e-9)
        d = cameras.direction(0.0, yaw)  # the view vector, east and north
        assert (d[0], d[1]) == pytest.approx((math.sin(math.radians(b)), math.cos(math.radians(b))), abs=1e-9)


@pytest.mark.parametrize("b, want", [(0, "N"), (22.4, "N"), (22.5, "NE"), (45, "NE"), (67.4, "NE"), (67.5, "E"),
                                     (90, "E"), (135, "SE"), (180, "S"), (225, "SW"), (270, "W"), (292.4, "W"),
                                     (292.5, "NW"), (337.4, "NW"), (337.5, "N"), (359.9, "N"), (-45, "NW"),
                                     (405, "NE"), (-180, "S")])
def test_compass_points(b, want):
    assert place.compass(b) == want


def test_face_turns_toward_a_point_by_the_grid():
    wf = town().world_frame()
    a = wf.to_level(547400, 120750)
    for (de, dn), want in (((0, 10), 0.0), ((10, 0), 90.0), ((0, -10), 180.0), ((-10, 0), 270.0), ((5, 5), 45.0)):
        b = wf.to_level(547400 + de, 120750 + dn)
        assert place.bearing(place.face(a, b)) == pytest.approx(want)


def test_grid_letters_over_the_whole_grid():
    """Against the letters laid out as the Ordnance Survey draws them: 500 km squares S T / N O / H J from the south
    west, each of 25 100 km squares lettered A-Z without I in rows from the north."""
    big = ["ST", "NO", "HJ"]
    rows = ["VWXYZ", "QRSTU", "LMNOP", "FGHJK", "ABCDE"]
    for e100 in range(7):
        for n100 in range(13):
            want = big[n100 // 5][e100 // 5] + rows[n100 % 5][e100 % 5]
            assert place.grid_letters(e100 * 100000 + 50000.5, n100 * 100000 + 99999.9) == want, (e100, n100)
    for e, n, want in ((547400, 120750, "TQ"), (0, 0, "SV"), (450000, 1250000, "HP"), (325000, 673000, "NT"),
                       (620000, 310000, "TG"), (130000, 830000, "NG")):
        assert place.grid_letters(e, n) == want
    for e, n in ((-1, 5), (5, -1), (700000, 5), (5, 1300000)):
        with pytest.raises(place.PlaceError):
            place.grid_letters(e, n)


@pytest.mark.parametrize("e, n, want", [(547400, 120750, "TQ 47400 20750"), (547312.99, 121534.99, "TQ 47312 21534"),
                                        (500000, 100000, "TQ 00000 00000"), (599999.9, 199999.9, "TQ 99999 99999"),
                                        (0.5, 0.5, "SV 00000 00000")])
def test_grid_refs_name_the_metre_square(e, n, want):
    assert place.grid_ref(e, n) == want


@pytest.mark.parametrize("text, want", [
    ("547400 120750", (547400.0, 120750.0)), ("547400,120750", (547400.0, 120750.0)),
    (" 547400.5 ,  120750.25 ", (547400.5, 120750.25)), ("TQ 47312 21534", (547312.0, 121534.0)),
    ("tq4731221534", (547312.0, 121534.0)), ("TQ 473 215", (547300.0, 121500.0)), ("TQ47", (540000.0, 170000.0)),
    ("SV 1 2", (10000.0, 20000.0)), ("HP 12345 67890", (412345.0, 1267890.0))])
def test_bng_from_text(text, want):
    assert place.parse_bng(text) == want


@pytest.mark.parametrize("text", ["TQ 4740 207", "TQ 123456 123456", "XX 1 1", "IA 1 1", "foo", "", "-5 10",
                                  "547400", "547400 120750 3", "800000 120750", "TQ"])
def test_bng_text_refused(text):
    with pytest.raises(place.PlaceError):
        place.parse_bng(text)


def test_a_grid_ref_reads_back_as_its_square():
    for e, n in ((547312.7, 121534.2), (546001.0, 118999.99), (412345.6, 1267890.1)):
        assert place.parse_bng(place.grid_ref(e, n)) == (math.floor(e), math.floor(n))


def test_camera_text():
    assert place.parse_camera("-59425,-91101,4394,-9.3,169.1") == (-59425.0, -91101.0, 4394.0, -9.3, 169.1)
    assert place.parse_camera(" 1 2, 3 4 5 ") == (1.0, 2.0, 3.0, 4.0, 5.0)
    for bad in ("1,2,3,4", "1,2,3,4,5,6", "a,b,c,d,e", ""):
        with pytest.raises(place.PlaceError):
            place.parse_camera(bad)


# --- the regions, the fit, the places ---------------------------------------------------------------------------------

def test_regions_are_found_by_their_definitions_boxes():
    w = town()
    for rid, box in w.boxes:
        b = json.loads((ROOT / "regions" / f"{rid}.json").read_text(encoding="utf-8"))["bbox_bng"]
        assert box == (b["min_e"], b["min_n"], b["max_e"], b["max_n"])
        assert w.region_at((box[0] + box[2]) / 2, (box[1] + box[3]) / 2) == rid
    assert w.region_at(500000, 100000) is None
    boxes = [("a", (0, 0, 10, 10)), ("b", (10, 0, 20, 10))]
    assert [place.region_at(e, n, boxes) for e, n in ((0, 0), (10, 5), (10.001, 5), (20, 10), (20.01, 10), (5, 10.01))] \
        == ["a", "a", "b", "b", None, None]


def test_latitude_and_longitude_within_two_metres_of_pyproj():
    w = town()
    fit = w.latlon
    assert fit.residual_m < 0.5
    w0 = min(b[0] for _, b in w.boxes)
    s0 = min(b[1] for _, b in w.boxes)
    e0 = max(b[2] for _, b in w.boxes)
    n0 = max(b[3] for _, b in w.boxes)
    geod = Geod(ellps="WGS84")
    worst = 0.0
    for i in range(11):
        for j in range(11):
            e, n = w0 + (e0 - w0) * i / 10, s0 + (n0 - s0) * j / 10
            lon, lat = bng_to_lonlat(e, n)
            got = fit(e, n)
            worst = max(worst, geod.inv(lon, lat, got[1], got[0])[2])
    assert worst < 2.0, worst
    e, n = (w0 + e0) / 2, (s0 + n0) / 2
    lon1, lat1 = bng_to_lonlat(e, n)
    lon2, lat2 = bng_to_lonlat(e, n + 1000.0)
    assert fit.grid_north() == pytest.approx(geod.inv(lon1, lat1, lon2, lat2)[0], abs=0.05)  # about 1.6 degrees here
    with pytest.raises(place.PlaceError):
        place.LatLonFit([(0, 0, 50, 0), (1000, 0, 50, 0.01)])
    with pytest.raises(place.PlaceError):
        place.LatLonFit([(0, 0, 50, 0), (1000, 0, 50, 0.01), (2000, 0, 50, 0.02)])  # in a line


def test_the_travel_list_puts_each_place_where_its_manifest_does():
    w = tiny()
    assert w.order == ["a", "b"] and w.latlon is None  # "gone" is not built; two origins make no fit
    world = dict(w.places())
    assert list(world) == ["a", "b"]
    a = {p["label"]: p for p in world["a"]}
    assert list(a) == ["start (the walker's spawn)", "view high-st", "view seam-north",
                       "view over (aerial: on the ground below)", "landmark St Saviour", "landmark Chapel (chapel-1)",
                       "landmark Chapel (chapel-2)"]
    assert (a["start (the walker's spawn)"]["x"], a["start (the walker's spawn)"]["y"]) == (10500.0, 5600.0)
    assert a["start (the walker's spawn)"]["yaw"] == 45.0
    hs = a["view high-st"]
    assert (hs["x"], hs["y"], hs["yaw"], hs["pitch"]) == (11000.0, 3000.0, 30.0, -3.0)
    assert w.world_frame().to_bng(hs["x"], hs["y"]) == pytest.approx(tuple(w.regions["a"]["viewpoints"][0]["from_bng"]))
    over = a["view over (aerial: on the ground below)"]
    assert over["pitch"] == 0.0 and over["yaw"] == -90.0
    church = a["landmark St Saviour"]
    assert church["yaw"] is None and church["look_cm"] == (church["x"], church["y"]) == (30000.0, 30000.0)
    assert w.world_frame().to_bng(church["x"], church["y"]) == pytest.approx((547700.0, 120450.0))
    assert [p["label"] for p in world["b"]] == ["view lane"]
    assert (world["b"][0]["x"], world["b"][0]["y"]) == (-20500.0, 1000.0)
    own = w.places("a")
    assert [rid for rid, _ in own] == ["a"]
    own_hs = next(p for p in own[0][1] if p["label"] == "view high-st")
    assert (own_hs["x"], own_hs["y"]) == (1000.0, -2000.0)  # a region's own level: its own frame
    assert w.frame("a").to_bng(own_hs["x"], own_hs["y"]) == w.world_frame().to_bng(hs["x"], hs["y"])


def test_level_names():
    w = town()
    assert place.level_region("L_new_town", w) == "new-town"
    assert place.level_region("UEDPIE_3_L_town_centre", w) == "town-centre"
    for name in ("L_uckfield", "UEDPIE_0_L_uckfield"):
        assert place.level_region(name, w) is None and place.is_world_level(name, w)
    for name in ("L_other", "", None, "XL_uckfield"):
        assert place.level_region(name, w) is None and not place.is_world_level(name, w)


# --- landing ------------------------------------------------------------------------------------------------------------

def test_a_landing_is_the_nearest_open_ground_never_a_house_tree_or_water():
    x0, y0 = 1000.0, 2000.0
    calls = []

    def probe(x, y):
        calls.append((x, y))
        d = math.hypot(x - x0, y - y0) / 100.0
        if d < 5.3:
            return "building", 900.0
        if x > x0 + 550.0:
            return "water", 100.0
        if y > y0 + 580.0:
            return "tree", 50.0
        if y < y0 - 580.0:
            return None, None
        return "ground", 123.0

    x, y, z = place.landing(x0, y0, probe)
    assert calls[0] == (x0, y0) and probe(x, y)[0] == "ground" and z == 123.0
    assert 5.3 <= math.hypot(x - x0, y - y0) / 100.0 <= 5.3 + place.RING_STEP_M
    assert x <= x0 + 550.0 and y0 - 580.0 <= y <= y0 + 580.0
    assert len([c for c in calls if math.isclose(math.hypot(c[0] - x0, c[1] - y0), 100.0)]) >= 8  # a full ring
    assert place.landing(5.0, 6.0, lambda x, y: ("ground", 7.0)) == (5.0, 6.0, 7.0)
    for kind in ("building", "tree", "water", "other", None):
        assert place.landing(0.0, 0.0, lambda x, y, k=kind: (k, 1.0), max_m=3.0) is None


# --- what the overlay says and the copy key copies -----------------------------------------------------------------------

def readout_in_new_town(ground=5100.0, build=None, cam=(1000.0, -2000.0, 5260.0), rot=(-7.5, 33.0)):
    w = town()
    return w, place.readout(w, w.frame("new-town"), "UEDPIE_0_L_new_town", cam, rot, ground,
                            build or {"commit": "abc1234", "built": "2026-12-13 22:23"})


def test_the_overlay_reads_the_view_in_the_towns_terms():
    w, r = readout_in_new_town()
    o = w.regions["new-town"]["coordinates"]["origin_bng"]
    assert (r["e"], r["n"]) == pytest.approx((o["e"] + 10.0, o["n"] + 20.0))
    assert (r["eye_od_m"], r["ground_od_m"], r["bearing"], r["compass"]) == (52.6, 51.0, 123.0, "SE")
    assert r["region"] == "new-town" and r["level"] == "L_new_town"
    assert r["grid_ref"] == place.grid_ref(o["e"] + 10.0, o["n"] + 20.0)
    wx, wy, wz = r["world_cm"]
    assert (wx, wy, wz) == pytest.approx((1000.0 + w.offsets["new-town"][0], -2000.0 + w.offsets["new-town"][1], 5260.0))
    lon, lat = bng_to_lonlat(r["e"], r["n"])
    assert Geod(ellps="WGS84").inv(lon, lat, r["lon"], r["lat"])[2] < 2.0
    assert r["true_bearing"] == pytest.approx(123.0 + w.latlon.grid_north())
    lines = place.overlay_lines(r, w)
    assert len(lines) == 8
    gr = r["grid_ref"]
    assert lines[0] == f"BNG  E {r['e']:.1f}  N {r['n']:.1f}    {gr}" and gr.startswith("TQ ")
    assert re.fullmatch(r"lat 50\.\d{5}  lon 0\.\d{5} E", lines[1])
    assert lines[2] == "ground 51.0 m OD    eye 52.6 m OD  (1.6 m up)"
    assert lines[3] == f"facing 123° SE grid  (true {123.0 + w.latlon.grid_north():.0f}°)    pitch -7.5°"
    assert lines[4] == "Unreal  x 1000  y -2000  z 5260 cm   pitch -7.5  yaw 33.0"
    assert lines[5] == f"level L_new_town    region new-town ({w.names['new-town']})"
    assert lines[6] == "build abc1234  2026-12-13 22:23"
    assert lines[7] == place.KEYS_LINE


def test_the_overlays_grid_ref_is_the_square_of_the_numbers_beside_it():
    w = town()
    x, _ = w.world_frame().to_level(547312.96, 0)
    _, y = w.world_frame().to_level(0, 121534.99)
    r = place.readout(w, w.world_frame(), "L_uckfield", (x, y, 5000.0), (0.0, 0.0), None, None)
    assert place.overlay_lines(r, w)[0].endswith("E 547313.0  N 121535.0    TQ 47313 21535")


def test_the_overlay_without_ground_region_fit_or_build():
    w = tiny()
    r = place.readout(w, w.world_frame(), "L_uckfield", (-90000.0, 0.0, 5000.0), (0.0, -90.0), None, None)
    lines = place.overlay_lines(r, w)
    assert r["region"] is None and "lat" not in r and "true_bearing" not in r
    assert lines[1] == "" and lines[2] == "ground ? m OD    eye 50.0 m OD"
    assert lines[3] == "facing 0° N grid    pitch 0.0°"
    assert lines[5] == "level L_uckfield    region outside the regions" and lines[6] == "build unknown"
    r = place.readout(w, w.world_frame(), None, (11000.0, 3000.0, 5000.0), (0.0, 0.0), 4900.0, None)
    assert place.overlay_lines(r, w)[5] == "level ?    region a (Alpha Road)"
    assert place.overlay_lines(place.readout(w, w.world_frame(), "L_x", (-20500.0, 1000.0, 1.0), (0, 0), 0.0, None),
                               w)[5] == "level L_x    region b"  # a name the same as its id is not said twice


def test_the_copied_view_is_a_camera_file_that_shoots_the_same_view(tmp_path):
    """The copy key's two entries, pasted into a camera file, pass cameras.py's reading, and both forms give the view
    the overlay read: "camera" in world-level cm, and "from" (AOD) + "bearing" + "pitch" in BNG."""
    w, r = readout_in_new_town()
    text = place.camera_entries(r)
    assert text.isascii()
    first, second, line = text.split("\n")
    assert first.endswith(",")
    doc = {"issue": 168, "lane": "unreal", "what": "a copied view", "cameras": [json.loads(first[:-1]), json.loads(second)]}
    path = tmp_path / "168-copied.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    cam, bng = cameras.parse_file(path)["cameras"]
    gr = r["grid_ref"]
    assert cam["id"] == gr.lower().replace(" ", "-") + "-123" and bng["id"] == cam["id"] + "-bng" and gr in cam["note"]
    _, r2 = readout_in_new_town(rot=(-7.5, -57.0))  # the same spot facing north: another id, one file holds both
    assert json.loads(place.camera_entries(r2).split("\n")[0][:-1])["id"] == gr.lower().replace(" ", "-") + "-033"
    x, y, z, pitch, yaw = cam["camera"]
    assert (x, y, z) == pytest.approx(r["world_cm"], abs=0.5) and (pitch, yaw) == (-7.5, 33.0)
    assert place.parse_camera(doc["cameras"][0]["camera"]) == tuple(cam["camera"])
    e, n, h, kind = bng["from"]
    assert kind == "aod" and cameras.to_world_cm((e, n, h), ORIGIN) == pytest.approx(r["world_cm"], abs=5.1)
    assert (cameras.bearing_yaw(bng["bearing"]) - 33.0) % 360.0 == pytest.approx(0.0, abs=0.06)
    assert bng["pitch"] == -7.5
    assert line.startswith(f"BNG {r['e']:.1f} {r['n']:.1f} ({gr}), lat 50.")
    assert "ground 51.0 m OD, eye 52.6 m OD, bearing 123 SE grid (true " in line
    assert line.endswith("pitch -7.5, L_new_town, build abc1234")


# --- the travel list ---------------------------------------------------------------------------------------------------

def test_the_travel_list_keys():
    w = tiny()
    m = place.TravelMenu(w.places(), w.names, "b")
    assert m.at() == ("region", "b", None) and m.open_rid == "b"
    m.key("Down")
    assert m.at()[2]["label"] == "view lane"
    m.key("Down")
    assert m.at() == ("region", "a", None)  # wraps to the top
    m.key("Up")
    assert m.at()[2]["label"] == "view lane"
    m.key("Left")
    assert m.at() == ("region", "b", None) and m.open_rid is None
    m.key("Up")
    assert m.at() == ("region", "a", None)
    assert m.key("Right") is None and m.open_rid == "a" and m.at() == ("region", "a", None)
    m.key("Down")
    m.key("Down")
    assert m.at()[2]["label"] == "view high-st"
    assert m.key("Enter") is m.at()[2]
    assert m.key("Up") is None and m.key("Up") is None
    assert m.key("Enter") is None and m.open_rid is None  # Enter on the open region shuts it
    m.key("Enter")
    assert m.open_rid == "a"
    m.key("Up")  # to b, at the bottom
    m.key("Right")
    assert m.open_rid == "b" and m.at() == ("region", "b", None)  # one region open at a time
    assert all(rid == "b" for kind, rid, _ in m.rows() if kind == "place")
    m.key("Unknown")
    assert m.at() == ("region", "b", None)
    assert place.TravelMenu(w.places(), w.names, "elsewhere").open_rid is None
    empty = place.TravelMenu([], {})
    assert empty.at() is None and empty.key("Down") is None


def test_the_travel_lists_window_follows_the_cursor():
    w = tiny()
    m = place.TravelMenu(w.places(), w.names, "a")
    rows = m.rows()
    assert len(rows) == 9
    for i in range(len(rows)):
        every = [line[2:] for line in m.lines(height=len(rows))[1:]]  # each row's text, the cursor's mark cut off
        lines = m.lines(height=4)
        assert lines[0].startswith("Travel: Up/Down")
        shown = [line for line in lines[1:] if not line.startswith("  ... ")]
        assert len(shown) == 4 and [line.startswith("> ") for line in shown].count(True) == 1
        first = every.index(shown[0][2:])
        assert [line[2:] for line in shown] == every[first:first + 4]
        assert shown[i - first].startswith("> ")  # the cursor's row, wherever it is
        assert lines[5:] == ([f"  ... {len(rows) - first - 4} more"] if first + 4 < len(rows) else [])
        m.key("Down")
    full = m.lines()
    assert full[1] == "> - a  (Alpha Road)" and full[2] == "       start (the walker's spawn)"
    assert full[-1] == "  + b" and not any(line.startswith("  ...") for line in full)


# --- devtools, under a fake unreal ---------------------------------------------------------------------------------------

class Comp:
    """A static mesh component: its mesh's path, and its collision as the tools set it."""

    def __init__(self, path):
        self.static_mesh = types.SimpleNamespace(get_path_name=lambda: path)
        # no collision, as water was built before D159.3; the engine's defaults: WorldStatic, blocking every channel
        self.enabled, self.object_type, self.responses = "none", "world_static", {"*": "block"}
        self.owner, self.stuck = None, False

    def get_owner(self):
        return self.owner

    def set_collision_response_to_all_channels(self, r):
        self.responses = {"*": r}

    def set_collision_response_to_channel(self, channel, r):
        self.responses[channel] = r

    def get_collision_response_to_channel(self, channel):
        return self.responses.get(channel, self.responses["*"])

    def set_collision_object_type(self, channel):
        self.object_type = channel

    def get_collision_object_type(self):
        return self.object_type

    def set_collision_enabled(self, how):
        if not self.stuck:  # stuck: the engine refused (a fault the selftest must catch)
            self.enabled = how

    def get_collision_enabled(self):
        return self.enabled

    def blocks_visibility(self):
        return self.enabled == "query" and self.get_collision_response_to_channel("visibility") == "block"

    def stops(self, channel):
        """Whether a trace on `channel` (the walker's "pawn", "visibility") meets it."""
        return self.enabled in ("query", "query_and_physics") and self.get_collision_response_to_channel(channel) == "block"


R = "/Game/Vuckfield/Regions/a"
HOUSE, TRUNK, BRIDGE, CHURCH = (30000.0, 3000.0), (30000.0, 10000.0), (30000.0, 20000.0), (30000.0, 30000.0)
RIVER_Y = (-20000.0, -19200.0)  # a band across the level, north of both regions
RIVER_BRIDGE = (-5000.0, -19600.0)  # a road bridge over it, 5 m above the water
SURROUND_X = 60000.0            # east of this, the surround's ground and no terrain


class Scene:
    """The fake level. Heights in world-level cm over the terrain (ground_cm, lifted by `lift`): a house 12 m square,
    a trunk 30 cm round, a bridge deck (a landmark) 0.55 m over the road it carries, a church (a landmark) on the
    terrain, the river (no collision: the tools switch it on for one trace; 40 cm deep, its bed 30 cm down) with a
    road bridge over it, and the surround."""

    def __init__(self, lift=0.0):
        self.lift = lift
        names = {"terrain": f"{R}/terrain/0123/terrain", "road": f"{R}/roads/0123/roads",
                 "house": f"{R}/buildings/0123/buildings", "trunk": f"{R}/trees/trunk/0123/tree_trunk",
                 "bridge": f"{R}/landmark_bridge/0123/landmark_bridge",
                 "church": f"{R}/landmark_church/0123/landmark_church", "water": f"{R}/water/0123/water",
                 "surround": "/Game/Vuckfield/World/surround/0123/surround_3", "deck": f"{R}/roads/4567/roads"}
        self.actors = {k: types.SimpleNamespace(name=k, static_mesh_component=Comp(p)) for k, p in names.items()}
        for a in self.actors.values():
            a.static_mesh_component.owner = a
        # the river's mesh: its bounds (centre, half-size), as Actor.get_actor_bounds gives them
        self.actors["water"].get_actor_bounds = lambda only_colliding: (Vec(0.0, -19600.0, 5000.0),
                                                                        Vec(20000.0, 400.0, 50.0))
        self.actors["lamp"] = types.SimpleNamespace(name="lamp", static_mesh_component=None)
        self.traces = 0

    def ground(self, x, y):
        return ground_cm(x, y) + self.lift

    def surfaces(self, x, y):
        g = self.ground(x, y)
        river = RIVER_Y[0] <= y <= RIVER_Y[1]
        out = [("surround" if x > SURROUND_X else "terrain", g - (30.0 if river else 0.0))]
        if river and self.actors["water"].static_mesh_component.blocks_visibility():
            out.append(("water", g + 10.0))
        if max(abs(x - RIVER_BRIDGE[0]), abs(y - RIVER_BRIDGE[1])) <= 400.0:
            out.append(("deck", g + 500.0))
        if max(abs(x - HOUSE[0]), abs(y - HOUSE[1])) <= 600.0:
            out.append(("house", g + 900.0))
        if math.hypot(x - TRUNK[0], y - TRUNK[1]) <= 30.0:
            out.append(("trunk", g + 1200.0))
        if max(abs(x - BRIDGE[0]), abs(y - BRIDGE[1])) <= 600.0:
            out.append(("road", g + 5.0))
        if max(abs(x - BRIDGE[0]), abs(y - BRIDGE[1])) <= 400.0:
            out.append(("bridge", g + 60.0))
        if max(abs(x - CHURCH[0]), abs(y - CHURCH[1])) <= 500.0:
            out.append(("church", g + 1500.0))
        return out

    def trace(self, world, start, end, channel, complex_, ignore, draw, ignore_self):
        assert (start.x, start.y) == (end.x, end.y) and end.z < start.z and channel == "visibility"
        self.traces += 1
        hits = [(z, self.actors[k]) for k, z in self.surfaces(start.x, start.y)
                if end.z <= z <= start.z and self.actors[k] not in ignore]
        if not hits:
            return None
        z, actor = max(hits, key=lambda h: h[0])
        t = [None] * 18
        t[4], t[9], t[10] = Vec(start.x, start.y, z), actor, actor.static_mesh_component
        return types.SimpleNamespace(to_tuple=lambda: tuple(t))

    def kind(self, x, y):
        k, _ = max(self.surfaces(x, y), key=lambda s: s[1])
        return k


class Pawn:
    def __init__(self):
        self.loc = Vec(0.0, 0.0, 6000.0)
        self.capsule_component = types.SimpleNamespace(get_scaled_capsule_half_height=lambda: 96.0)
        self.stops = 0
        self.character_movement = types.SimpleNamespace(stop_movement_immediately=self.stop)
        self.teleports = []

    def stop(self):
        self.stops += 1

    def get_actor_location(self):
        return self.loc

    def set_actor_location(self, v, sweep, teleport):
        self.loc = v
        self.teleports.append((sweep, teleport))


class PC:
    EYE_CM = 64.0  # the camera over the capsule's centre

    def __init__(self, pawn):
        self.pawn, self.held, self.hud, self.polled, self.ticks = pawn, set(), None, [], {}
        self.rot = types.SimpleNamespace(roll=0.0, pitch=0.0, yaw=0.0)
        self.player_camera_manager = types.SimpleNamespace(
            get_camera_location=lambda: Vec(pawn.loc.x, pawn.loc.y, pawn.loc.z + self.EYE_CM),
            get_camera_rotation=lambda: self.rot)

    def get_controlled_pawn(self):
        return self.pawn

    def get_control_rotation(self):
        return self.rot

    def set_control_rotation(self, r):
        self.rot = r

    def is_input_key_down(self, key):
        self.polled.append(key.key_name)
        return key.key_name in self.held

    def client_set_hud(self, cls):
        self.hud = cls()

    def get_hud(self):
        return self.hud

    def frame(self, n=1):
        for _ in range(n):
            for cb in list(self.ticks.values()):  # Slate's post-tick callbacks, then the HUD's draw
                cb(0.0)
            if hasattr(self.hud, "receive_draw_hud"):
                self.hud.receive_draw_hud(1920, 1080)


class Name:
    """unreal.Name: no str itself; str() gives its text."""

    def __init__(self, text):
        self.text = text

    def __str__(self):
        return self.text


class Stamp:
    """The importer's build stamp as Play finds it: an actor whose tags are Names."""

    def __init__(self, tags):
        self.tags = [Name(t) for t in tags]

    def get_editor_property(self, name):
        return {"tags": self.tags}[name]


class Clock:
    """devtools' time: a second passes each time it is read."""

    def __init__(self):
        self.t = 1000.0

    def time(self):
        self.t += 1.0
        return self.t


@pytest.fixture
def dt(tmp_path, monkeypatch):
    """(devtools, fake unreal, scene, pc) in a Play of the world level L_uckfield on tiny()."""
    u = fake_unreal(tmp_path)
    scene, pawn = Scene(), Pawn()
    pc = PC(pawn)
    u.scene, u.pc, u.console, u.registered = scene, pc, [], []
    u.world = types.SimpleNamespace(get_name=lambda: "UEDPIE_0_L_uckfield")

    class Key:
        def set_editor_property(self, name, value):
            setattr(self, name, value)

    u.Key, u.Vector = Key, Vec
    u.Rotator = lambda roll=0.0, pitch=0.0, yaw=0.0: types.SimpleNamespace(roll=roll, pitch=pitch, yaw=yaw)
    u.TraceTypeQuery = types.SimpleNamespace(ECC_VISIBILITY="visibility")
    u.CollisionResponseType = types.SimpleNamespace(ECR_IGNORE="ignore", ECR_BLOCK="block")
    u.CollisionChannel = types.SimpleNamespace(ECC_VISIBILITY="visibility", ECC_PAWN="pawn",
                                               ECC_WORLD_STATIC="world_static")
    u.CollisionEnabled = types.SimpleNamespace(QUERY_ONLY="query", NO_COLLISION="none",
                                               QUERY_AND_PHYSICS="query_and_physics")
    u.StaticMeshActor = type("StaticMeshActor", (), {})
    # the importer's stamp in the level (vuckfield_ue._stamp_build): an actor's tags, as Unreal gives Names back
    u.stamps = [["vuckfield_build", "commit=abc1234", "built=2026-12-13T22:23:01"]]
    u.GameplayStatics = types.SimpleNamespace(
        get_player_controller=lambda w, i: pc if w is u.world else None,
        get_all_actors_of_class=lambda w, cls: list(scene.actors.values()),
        get_all_actors_with_tag=lambda w, tag: [Stamp(s) for s in u.stamps if w is u.world and tag in s],
        set_global_time_dilation=lambda w, d: None)
    u.command_line, u.packaged, u.shoot = "UnrealEditor.exe vuckfield.uproject", False, True

    def console(world, cmd, pc_=None):
        u.console.append(cmd)
        if cmd.startswith("py vf.py "):  # PythonScriptPlugin: the file on sys.path, the rest as its sys.argv
            with mock.patch.object(sys, "argv", ["vf.py"] + shlex.split(cmd)[2:]):
                runpy.run_path(str(UE_PY / "vf.py"))
        elif cmd.startswith("shot ") and u.shoot:
            m = re.fullmatch(r'shot filename="([^"]+)"( -nosuffix)?', cmd)  # FParse: the dash, or a 00000 suffix
            p = Path(m.group(1))
            (p if m.group(2) else p.with_name(p.stem + "00000" + p.suffix)).write_bytes(b"png")

    u.SystemLibrary = types.SimpleNamespace(
        line_trace_single=scene.trace, execute_console_command=console,
        get_command_line=lambda: u.command_line, is_packaged_for_distribution=lambda: u.packaged)
    u.ticks = pc.ticks  # the Slate ticks each frame calls: handle -> callback

    def register(cb):
        u.registered.append(cb)
        u.ticks[len(u.registered)] = cb
        return len(u.registered)

    u.register_slate_post_tick_callback = register
    u.unregister_slate_post_tick_callback = lambda handle: u.ticks.pop(handle)
    u.is_editor = lambda: True
    u.playing = u.world  # the editor's game world: Play's, or None
    u.UnrealEditorSubsystem = "UnrealEditorSubsystem (dt)"
    subsystem = u.get_editor_subsystem
    u.get_editor_subsystem = lambda cls: (types.SimpleNamespace(get_game_world=lambda: u.playing)
                                          if cls == u.UnrealEditorSubsystem else subsystem(cls))
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            devtools = importlib.import_module("vuckfield_ue.devtools")
            monkeypatch.setattr(devtools, "load_world", lambda repo: tiny())
            monkeypatch.setattr(devtools, "build_info", lambda level, folder: {"commit": "abc1234",
                                                                               "built": "2026-12-13 22:23"})
            monkeypatch.setattr(devtools, "time", Clock())
            monkeypatch.setattr(devtools, "_after", lambda s: (lambda: True))

            def no_clipboard(text):
                raise AssertionError("the real clipboard was used")

            monkeypatch.setattr(devtools, "_set_clipboard", no_clipboard)
            monkeypatch.setitem(devtools._clip, "set", no_clipboard)
            devtools._state.update(tools=None, handle=None, suppressed=None, last_look=0.0, failed=None)
            yield devtools, u, scene, pc
        finally:
            sys.path.remove(str(UE_PY))


def attached(devtools, u, pc):
    t = devtools.attach(u.world, pc)
    pc.frame()
    return t


def test_kinds_of_what_a_trace_meets():
    dtools = _devtools_alone()
    for path, want in (("/Game/Vuckfield/Regions/new_town/terrain/0a1b2c3d4e/terrain", "ground"),
                       ("/Game/Vuckfield/Regions/x/roads/0123/roads", "ground"),
                       ("/Game/Vuckfield/Regions/x/rail/0123/rail", "ground"),
                       ("/Game/Vuckfield/World/surround/0123/surround_3", "ground"),
                       ("/Game/Vuckfield/Regions/x/buildings/0123/buildings", "building"),
                       ("/Game/Vuckfield/Regions/x/trees/trunk/0123/tree_trunk", "tree"),
                       ("/Game/Vuckfield/Regions/x/water/0123/water", "water"),
                       ("/Game/Vuckfield/Regions/x/landmark_holy-cross/0123/landmark_holy-cross", "landmark"),
                       ("/Game/Vuckfield/Regions/x/benches/0123/benches", "other"),
                       ("/Game/Vuckfield/Regions/x", "other"), ("/Game/Other/Regions/x/terrain/0/t", "other"),
                       ("/Engine/BasicShapes/Cube", "other"), ("", "other")):
        assert dtools.kind_of_path(path) == want, path
    assert dtools.kind_of(None) == "other" and dtools.kind_of(types.SimpleNamespace(static_mesh=None)) == "other"
    assert set(dtools.GROUND_KEYS) == set(cameras.GROUND)  # the ground the camera files' sight test stands on


def _devtools_alone():
    """devtools under the shared fake unreal, for what needs no level."""
    u = fake_unreal(Path("."))
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            return importlib.import_module("vuckfield_ue.devtools")
        finally:
            sys.path.remove(str(UE_PY))


@pytest.mark.parametrize("cmd, env, off", [
    ("UnrealEditor.exe vuckfield.uproject", {}, False), ("x -unattended -nosplash", {}, True),
    ("x -Unattended", {}, True), ("x -VuckfieldNoDevTools", {}, True), ("x", {"VUCKFIELD_DEVTOOLS": "0"}, True),
    ("x", {"VUCKFIELD_DEVTOOLS": "1"}, False)])
def test_the_switch(cmd, env, off):
    assert _devtools_alone().switched_off(cmd, env) is off


def test_install_looks_for_play_only_when_switched_on(dt, monkeypatch):
    devtools, u, _, _ = dt
    monkeypatch.delenv("VUCKFIELD_DEVTOOLS", raising=False)
    u.command_line = "UnrealEditor.exe vuckfield.uproject -unattended"
    assert devtools.install() is False and u.registered == []
    u.command_line, u.packaged = "UnrealEditor.exe vuckfield.uproject", True
    assert devtools.install() is False and u.registered == []
    u.packaged = False
    assert devtools.install() is True and devtools.install() is True and len(u.registered) == 1


def test_play_gets_the_overlay_unless_a_check_runs(dt):
    devtools, u, _, pc = dt
    u.is_editor = lambda: True
    playing = {"world": None}
    u.UnrealEditorSubsystem = "ues"
    u.get_editor_subsystem = lambda cls: types.SimpleNamespace(get_game_world=lambda: playing["world"])
    devtools._look(0.0)
    assert pc.hud is None and devtools.tools() is None
    playing["world"] = u.world
    devtools._state["last_look"] = 0.0
    devtools.suppress("automation")
    devtools._look(0.0)
    assert pc.hud is None
    devtools._state.update(suppressed=None, last_look=0.0)
    devtools._look(0.0)
    assert type(pc.hud).__name__ == devtools.HUD_NAME and devtools.tools().level_name == "L_uckfield"
    t = devtools.tools()
    devtools._state["last_look"] = 0.0
    devtools._look(0.0)
    assert devtools.tools() is t  # attached once: the same tools (their back stack, the list) frame after frame
    devtools._state["last_look"] = devtools.time.t + 0.7  # 0.3 s before the clock's next reading: too soon to look
    pc.hud = None
    devtools._look(0.0)
    assert pc.hud is None
    playing["world"] = None
    devtools._state["last_look"] = 0.0
    devtools._look(0.0)
    assert devtools.tools() is None  # Play ended


def test_build_info_reads_the_importers_report(tmp_path):
    dtools = _devtools_alone()
    (tmp_path / "report_new-town.json").write_text(json.dumps({"level": "/Game/Vuckfield/L_new_town"}))
    (tmp_path / "report_world.json").write_text(json.dumps({"level": "/Game/Vuckfield/L_uckfield", "commit": "abc1234+",
                                                            "started": "2026-12-13T22:23:01"}))
    (tmp_path / "report_broken.json").write_text("{")
    assert dtools.build_info("UEDPIE_0_L_uckfield", str(tmp_path)) == {"commit": "abc1234+", "built": "2026-12-13 22:23"}
    assert dtools.build_info("L_new_town", str(tmp_path)) == {"commit": "unknown", "built": ""}
    assert dtools.build_info("L_elsewhere", str(tmp_path)) is None
    assert dtools.build_info("L_uckfield", str(tmp_path / "missing")) is None


def test_the_overlay_names_the_build_the_level_carries(dt):
    """#168 follow-up: the build line reads the importer's stamp in the level in Play, and the report only for a level
    built before it (the report of 2026-12-13 22:23 named no commit: "build unknown")."""
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    assert t.build == {"commit": "abc1234", "built": "2026-12-13 22:23", "from": "level"}
    assert devtools.place.overlay_lines(t.readout(), t.data)[6] == "build abc1234  2026-12-13 22:23"
    u.stamps = [["vuckfield_build", "commit=def5678+", "built=2026-12-14T05:01:30"]]
    assert devtools.Tools(u.world, pc).build == {"commit": "def5678+", "built": "2026-12-14 05:01", "from": "level"}
    u.stamps = []  # a level built before the stamp: its report's (here build_info's fake)
    assert devtools.Tools(u.world, pc).build == {"commit": "abc1234", "built": "2026-12-13 22:23"}

    def broken(world, tag):
        raise RuntimeError("no such function")

    u.stamps = [["vuckfield_build", "commit=def5678", "built=x"]]
    u.GameplayStatics.get_all_actors_with_tag = broken
    assert devtools.Tools(u.world, pc).build == {"commit": "abc1234", "built": "2026-12-13 22:23"}


def test_a_stamps_tags_are_read_back_as_written():
    place = _devtools_alone().place
    tags = place.build_tags("abc1234+", "2026-12-14T05:01:30")
    assert tags == ["vuckfield_build", "commit=abc1234+", "built=2026-12-14T05:01:30"]
    assert place.build_from_tags(tags) == {"commit": "abc1234+", "built": "2026-12-14 05:01", "from": "level"}
    assert place.build_from_tags(place.build_tags(None, "t")) == {"commit": "unknown", "built": "t", "from": "level"}
    assert place.build_from_tags(tags[1:]) is None and place.build_from_tags(None) is None  # no stamp
    assert place.COMMIT.match("abc1234+") and place.COMMIT.match("0123456789abcdef0123456789abcdef01234567")
    assert not any(place.COMMIT.match(c) for c in ("unknown", "abc123", "abc1234++", "ABC1234", ""))


def test_go_stands_on_open_ground(dt):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    msg = devtools.command(["go", "547510", "120720"])
    assert msg == "went to TQ 47510 20720"
    x, y = 11000.0, 3000.0
    assert (pc.pawn.loc.x, pc.pawn.loc.y) == (x, y)
    assert pc.pawn.loc.z == pytest.approx(scene.ground(x, y) + 96.0 + devtools.LIFT_CM)
    assert pc.pawn.teleports[-1] == (False, True) and pc.pawn.stops == 1
    r = t.readout(fresh_ground=True)
    assert (r["e"], r["n"], r["region"]) == (547510.0, 120720.0, "a")
    assert r["ground_od_m"] == pytest.approx(scene.ground(x, y) / 100.0)
    assert t.said[0] == msg
    assert devtools.command(["go", "TQ", "47510", "20720"]) == "went to TQ 47510 20720"


@pytest.mark.parametrize("where, kind", [(HOUSE, "house"), (TRUNK, "trunk"), (CHURCH, "church"),
                                         ((5000.0, -19600.0), "water")])
def test_a_jump_never_lands_in_a_house_a_trunk_a_landmark_or_the_river(dt, where, kind):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    e, n = t.frame.to_bng(*where)
    if kind == "water":
        assert scene.kind(*where) == "terrain"  # the river has no collision: a plain trace meets its bed
    else:
        assert scene.kind(*where) == kind
    msg = devtools.command(["go", f"{e}", f"{n}"])
    x, y = pc.pawn.loc.x, pc.pawn.loc.y
    assert scene.kind(x, y) in ("terrain", "surround") and not RIVER_Y[0] <= y <= RIVER_Y[1]
    assert msg.startswith("went to ") and "m from the spot asked for" in msg
    assert pc.pawn.loc.z == pytest.approx(scene.ground(x, y) + 96.0 + devtools.LIFT_CM)
    assert scene.actors["water"].static_mesh_component.enabled == "none"  # the walker wades it again


def test_a_landmark_over_a_road_is_ground(dt):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    msg = devtools.command(["go", *(f"{v}" for v in t.frame.to_bng(*BRIDGE))])
    assert "m from the spot" not in msg and (pc.pawn.loc.x, pc.pawn.loc.y) == BRIDGE
    assert pc.pawn.loc.z == pytest.approx(scene.ground(*BRIDGE) + 60.0 + 96.0 + devtools.LIFT_CM)


def test_a_bridge_over_the_river_is_ground(dt):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    msg = devtools.command(["go", *(f"{v}" for v in t.frame.to_bng(*RIVER_BRIDGE))])
    assert "m from the spot" not in msg and (pc.pawn.loc.x, pc.pawn.loc.y) == RIVER_BRIDGE
    assert pc.pawn.loc.z == pytest.approx(scene.ground(*RIVER_BRIDGE) + 500.0 + 96.0 + devtools.LIFT_CM)
    assert scene.actors["water"].static_mesh_component.enabled == "none"


def test_the_surround_is_ground(dt):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    devtools.command(["go", *(f"{v}" for v in t.frame.to_bng(SURROUND_X + 5000.0, 0.0))])
    assert (pc.pawn.loc.x, pc.pawn.loc.y) == (SURROUND_X + 5000.0, 0.0)


def test_commands_refused_and_back(dt):
    devtools, u, scene, pc = dt
    assert devtools.command(["go", "547510", "120720"]).startswith("the dev tools are not attached")
    assert "go <E> <N>" in devtools.command(["help"])
    t = attached(devtools, u, pc)
    start = (pc.pawn.loc.x, pc.pawn.loc.y, pc.pawn.loc.z)
    assert devtools.command(["back"]) == "refused: nowhere to go back to"
    assert devtools.command(["go", "-5", "10"]).startswith("refused: ")
    assert devtools.command(["go", "XX", "1", "1"]).startswith("refused: ")
    assert devtools.command(["fly"]) == "refused: unknown command 'fly': py vf.py help"
    assert devtools.command([]) == devtools.HELP and t.command(["?"]) == devtools.HELP
    pc.set_control_rotation(types.SimpleNamespace(roll=0.0, pitch=-2.0, yaw=77.0))
    devtools.command(["go", "547510", "120720"])
    assert pc.rot.yaw == 77.0 and pc.rot.pitch == 0.0  # go keeps the heading, levels the eye
    devtools.command(["go", "547195", "120740"])
    assert devtools.command(["back"]) == "went back"
    assert (pc.pawn.loc.x, pc.pawn.loc.y) == (11000.0, 3000.0)
    devtools.command(["back"])
    assert (pc.pawn.loc.x, pc.pawn.loc.y, pc.pawn.loc.z) == start and (pc.rot.pitch, pc.rot.yaw) == (-2.0, 77.0)
    assert devtools.command(["overlay", "off"]) == "overlay off" and not t.show
    assert devtools.command(["overlay"]) == "overlay on" and t.show
    assert devtools.command(["list"]) == "travel list open" and devtools.command(["list"]) == "travel list shut"
    pc.pawn = None
    assert devtools.command(["go", "547510", "120720"]) == "refused: no walker to move"


def test_view_takes_a_camera_files_world_cm_in_a_regions_own_level(dt):
    devtools, u, scene, pc = dt
    u.world.get_name = lambda: "UEDPIE_0_L_a"
    t = attached(devtools, u, pc)
    assert t.level_region == "a" and t.level_name == "L_a"
    msg = devtools.command(["view", "11000,3000,9999,-5,45"])  # world-level cm: high-st, 10 m east of a's origin
    assert msg == "went to the view at TQ 47510 20720"
    assert (pc.pawn.loc.x, pc.pawn.loc.y) == (1000.0, -2000.0)  # a's own frame
    assert (pc.rot.pitch, pc.rot.yaw) == (-5.0, 45.0)
    r = t.readout()
    assert (r["e"], r["n"]) == (547510.0, 120720.0) and r["world_cm"][:2] == pytest.approx((11000.0, 3000.0))
    assert devtools.command(["view", "1,2,3"]).startswith("refused: ")


def test_the_keys(dt):
    devtools, u, scene, pc = dt
    assert not {"F1", "F2", "F3", "F4", "F5", "F8", "F9", "F10", "F11", "F12", "Tilde"} & set(devtools.KEYS.values())
    for key in devtools.KEYS.values():
        assert key in place.KEYS_LINE and key in devtools.HELP
    copied = []
    devtools._clip["set"] = copied.append
    t = attached(devtools, u, pc)
    pc.held = {"F6"}
    pc.frame(2)  # held for two frames: one press
    assert t.show is False
    pc.held = set()
    pc.frame()
    pc.held = {"F6"}
    pc.frame()
    assert t.show is True
    pc.held = {"Down", "Enter"}  # the list's keys do nothing while it is shut
    pc.frame()
    assert t.menu is None and (pc.pawn.loc.x, pc.pawn.loc.y) == (0.0, 0.0)
    pc.held = {"F7"}
    pc.frame()
    assert len(copied) == 1 and copied[0] == place.camera_entries(t.readout(fresh_ground=True))
    assert t.said[0] == "view copied (and in the log: VUCKFIELD VIEW)"
    assert any(m.startswith("VUCKFIELD VIEW\n") for _, m in u.logs)
    pc.polled.clear()
    pc.frame()
    assert sorted(pc.polled) == sorted(devtools.KEYS.values())  # the list's keys are read only while it is open
    pc.held = {"Tab"}
    pc.frame()
    pc.polled.clear()
    pc.frame()
    assert sorted(pc.polled) == sorted([*devtools.KEYS.values(), *devtools.MENU_KEYS])
    assert t.menu is not None and t.menu.at() == ("region", "a", None)  # (0, 0) is in a
    for keys in ({"Right"}, set(), {"Down"}, set(), {"Down"}, set(), {"Enter"}):  # a, start, view high-st
        pc.held = keys
        pc.frame()
    assert t.menu is None and (pc.pawn.loc.x, pc.pawn.loc.y) == (11000.0, 3000.0) and pc.rot.yaw == 30.0
    assert t.said[0] == "went to view high-st"
    devtools._clip["set"] = lambda text: (_ for _ in ()).throw(OSError("held"))
    t.on_key("F7")
    assert t.said[0] == "view in the log (VUCKFIELD VIEW); the clipboard refused: held"


def test_a_landmark_in_the_list_is_faced(dt):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    church = next(p for p in t.data.places()[0][1] if p["label"] == "landmark St Saviour")
    assert t.travel(church).startswith("went to landmark St Saviour (")  # moved off the church's roof
    x, y = pc.pawn.loc.x, pc.pawn.loc.y
    assert pc.rot.yaw == pytest.approx(math.degrees(math.atan2(CHURCH[1] - y, CHURCH[0] - x)))


def test_the_overlay_and_the_list_are_drawn(dt):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    devtools.command(["go", "547510", "120720"])
    pc.hud.texts.clear(), pc.hud.rects.clear()
    pc.frame()
    texts = [s for s, _, _ in pc.hud.texts]
    r = t.readout()
    assert texts == [line for line in place.overlay_lines(r, t.data) if line] + ["went to TQ 47510 20720"]
    (x, y, w, h), = pc.hud.rects
    assert x + w == pytest.approx(1920 - devtools.MARGIN) and y == devtools.MARGIN  # top right, against the edge
    assert all(x < tx < x + w for _, tx, _ in pc.hud.texts)
    t.on_key("Tab")
    pc.hud.texts.clear(), pc.hud.rects.clear()
    pc.frame()
    assert len(pc.hud.rects) == 2 and pc.hud.rects[1][0] == devtools.MARGIN  # the list at the left
    assert [s for s, _, _ in pc.hud.texts][-len(t.menu.lines()):] == t.menu.lines()
    t.on_key("F6")
    pc.hud.texts.clear(), pc.hud.rects.clear()
    pc.frame()
    assert len(pc.hud.rects) == 1 and pc.hud.texts[0][0].startswith("Travel:")  # the list alone
    t.on_key("Tab")
    pc.hud.texts.clear(), pc.hud.rects.clear()
    pc.frame()
    assert pc.hud.texts == [] and pc.hud.rects == []
    t.view = lambda: 1 / 0
    pc.frame(3)  # a broken overlay says so once and Play goes on
    assert t.errors == 3 and len([m for k, m in u.logs if k == "warning" and "ZeroDivisionError" in m]) == 1


def drive(steps, pc, frames=3, limit=100):
    for wait in steps:
        for _ in range(limit):
            pc.frame(frames)
            if wait():
                break
        else:
            raise AssertionError("a wait never ended")


AS_BUILT = {  # the water's collision as the importer leaves it: (enabled, object type, responses)
    "none": ("none", "world_static", {"*": "block"}),  # before D159.3
    "queries": ("query", "world_static", {"*": "ignore"}),  # D159.3: the grass's rays stop at it, nothing else does
}


def _built_water(scene, state):
    w = scene.actors["water"].static_mesh_component
    w.enabled, w.object_type, w.responses = AS_BUILT[state][0], AS_BUILT[state][1], dict(AS_BUILT[state][2])
    return w


def _as_built(w, state):
    enabled, object_type, responses = AS_BUILT[state]
    return (w.enabled, w.object_type) == (enabled, object_type) and all(
        w.get_collision_response_to_channel(ch) == responses["*"] for ch in ("visibility", "pawn", "camera"))


@pytest.mark.parametrize("state", list(AS_BUILT))
def test_the_checks_selftest_passes_on_a_level_that_matches_its_manifests(dt, tmp_path, state):
    devtools, u, scene, pc = dt
    water = _built_water(scene, state)
    devtools.suppress("automation")  # as a check runs it
    out = {}
    drive(devtools.selftest(u.world, out, str(tmp_path / "shots")), pc)
    res = out["devtools"]
    assert res["error"] is None, res["error"]
    assert [c["check"] for c in res["checks"] if not c["ok"]] == []
    assert res["ok"] is True and len(res["checks"]) == 36
    assert res["checks"][-1]["check"] == "the overlay names the level's own build"
    names = [c["check"] for c in res["checks"]]
    assert names[:3] == ["the tools attached themselves to Play", "the overlay's HUD", "console go: said (a/high-st)"]
    assert "travel: E (b/lane)" in names and "landmark: landed off it (a/landmark St Saviour)" in names
    assert "river: landed off the water" in names
    assert not RIVER_Y[0] <= pc.pawn.loc.y <= RIVER_Y[1]  # the last jump: beside the river
    assert _as_built(water, state)  # solid to the visibility channel only while the tools traced it
    assert "river: the water's collision as the build left it, the walker wading it" in names
    assert u.ticks == {} and devtools._state["suppressed"] == "automation"  # its look gone, the check's switch back
    assert [Path(s["file"]).name for s in res["shots"]] == ["overlay-b.png", "travel-list.png"]
    assert all(Path(s["file"]).exists() for s in res["shots"])
    assert u.console[0] == "py vf.py go 547510.00 120720.00"
    assert res["lines"][0].startswith("BNG  E 54") and "TQ " in res["lines"][0]
    assert type(pc.hud).__name__ == "FakeHUD" and devtools.tools() is None  # the engine's HUD again
    assert devtools._clip["set"] is devtools._set_clipboard  # the clipboard's own again; never used


@pytest.mark.parametrize("fault, failing", [
    ("ground", ["go: ground m OD", "travel: ground m OD"]),
    ("no shot", []),
    ("no travel", None),
    ("water never solid", ["a spot on the water"]),
    ("every landmark on the ground", ["a landmark not on open ground"]),
    ("no look", ["the tools attached themselves to Play"]),
    ("no stamp", ["the overlay names the level's own build"]),  # a report's commit is not the level's own
    ("stamp names no commit", ["the overlay names the level's own build"]),
    ("two stamps", ["the overlay names the level's own build"]),
    ("landing far", None)])
def test_the_checks_selftest_fails_on_a_wrong_number(dt, tmp_path, fault, failing, monkeypatch):
    devtools, u, scene, pc = dt
    if fault == "ground":
        scene.lift = 100.0  # the level 1 m above where the manifests say
    elif fault == "no shot":
        u.shoot = False
        (tmp_path / "shots").mkdir()
        (tmp_path / "shots" / "travel-list.png").write_bytes(b"an earlier run's")  # never counted as this run's
    elif fault == "water never solid":
        scene.actors["water"].static_mesh_component.stuck = True
    elif fault == "every landmark on the ground":  # the church drawn as a road: no landmark to land beside
        scene.actors["church"].static_mesh_component.static_mesh = types.SimpleNamespace(
            get_path_name=lambda: f"{R}/roads/0123/roads")
    elif fault == "no look":
        u.is_editor = lambda: False  # _look finds no game world (here the standalone search finds none either)
        u.ObjectIterator = lambda cls: iter(())
    elif fault == "no stamp":
        u.stamps = []
    elif fault == "stamp names no commit":  # git could not tell when it was built
        u.stamps = [["vuckfield_build", "commit=unknown", "built=2026-12-13T22:23:01"]]
    elif fault == "two stamps":  # one a rebuild failed to clear: which build the overlay names is a guess
        u.stamps = u.stamps + [["vuckfield_build", "commit=def5678", "built=2026-12-12T09:00:00"]]
    elif fault == "landing far":  # open ground, but past the landing's own 40 m search
        real = devtools.place.landing

        def far(x, y, probe, **kw):
            spot = real(x, y, probe, **kw)
            return None if spot is None else (spot[0] + 8000.0, spot[1], spot[2])

        monkeypatch.setattr(devtools.place, "landing", far)
    else:
        devtools.Tools.travel = lambda self, p: "went nowhere"
    out = {}
    drive(devtools.selftest(u.world, out, str(tmp_path / "shots")), pc)
    res = out["devtools"]
    assert res["ok"] is False
    if failing is not None:
        assert [c["check"] for c in res["checks"] if not c["ok"]] == failing and res["error"] is None
    if fault == "no shot":
        assert [s["ok"] for s in res["shots"]] == [False, False]
    if fault == "no travel":
        assert "travel: E (b/lane)" in [c["check"] for c in res["checks"] if not c["ok"]]
    if fault == "landing far":
        failed = [c["check"] for c in res["checks"] if not c["ok"]]
        assert "landmark: landed off it (a/landmark St Saviour)" in failed and "river: landed off the water" in failed
    assert any("VUCKFIELD DEVTOOLS selftest: FAIL" in m for _, m in u.logs)


def test_the_selftest_attaches_without_its_look_when_the_look_fails(dt, tmp_path):
    devtools, u, scene, pc = dt
    u.playing = None  # the look never sees Play: the selftest attaches by hand and says the look failed
    out = {}
    drive(devtools.selftest(u.world, out, str(tmp_path / "shots")), pc)
    res = out["devtools"]
    assert [c["check"] for c in res["checks"] if not c["ok"]] == ["the tools attached themselves to Play"]
    assert len(res["checks"]) == 36


def test_the_selftest_never_lets_an_error_through(dt, tmp_path):
    devtools, u, scene, pc = dt
    devtools.street_views = lambda data: []  # nothing to jump to: an IndexError inside
    out = {}
    drive(devtools.selftest(u.world, out, str(tmp_path / "shots")), pc)
    assert out["devtools"]["ok"] is False and "IndexError" in out["devtools"]["error"]
    assert type(pc.hud).__name__ == "FakeHUD"


def test_an_error_after_every_check_passed_still_fails_the_selftest(dt, tmp_path, monkeypatch):
    devtools, u, scene, pc = dt

    def boom(r, world):
        raise ValueError("boom")

    monkeypatch.setattr(devtools.place, "overlay_lines", boom)  # its last step; the HUD's frames swallow it
    out = {}
    drive(devtools.selftest(u.world, out, str(tmp_path / "shots")), pc)
    res = out["devtools"]
    assert all(c["ok"] for c in res["checks"]) and all(s["ok"] for s in res["shots"]) and len(res["checks"]) == 36
    assert res["ok"] is False and "ValueError: boom" in res["error"]


def test_street_views_are_the_first_off_the_seams_in_each_region():
    dtools = _devtools_alone()
    assert [(rid, vp["id"]) for rid, vp in dtools.street_views(tiny())] == [("a", "high-st"), ("b", "lane")]


# --- the checks: the selftest after the world's walks, and its verdict --------------------------------------------------

def walk_level_steps(tmp_path, region, pawn=True):
    u = fake_unreal(tmp_path)
    playing = {"on": False}
    les = u.get_editor_subsystem("LevelEditorSubsystem")
    les.editor_request_begin_play = lambda: playing.update(on=True)
    les.editor_request_end_play = lambda: playing.update(on=False)
    les.is_in_play_in_editor = lambda: playing["on"]
    u.GameplayStatics = types.SimpleNamespace(get_player_pawn=lambda w, i: object() if pawn else None,
                                              set_global_time_dilation=lambda w, d: None)
    order = []
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            automation = importlib.import_module("vuckfield_ue.automation")
            automation._after = lambda seconds: (lambda: True)

            def routes(world, pawn_, region_, manifest, out, pace, fast=None):
                order.append("walks")
                yield lambda: True

            def selftest(world, out, shots_dir, live=False):
                order.append(("selftest", Path(shots_dir).name, live))
                out["devtools"] = {"ok": True}
                yield lambda: True

            automation._walk_routes = routes
            automation.devtools.selftest = selftest
            automation.time = Clock()  # no walker: _walk_level waits 90 s for one, here 90 reads of the clock
            for wait in automation._walk_level("/Game/L", region, {"walks": []}, {}):
                assert any(wait() for _ in range(100))
        finally:
            sys.path.remove(str(UE_PY))
    return order


def test_the_world_levels_play_tests_the_tools_after_its_walks(tmp_path):
    assert walk_level_steps(tmp_path, "world") == ["walks", ("selftest", "devtools", False)]
    assert walk_level_steps(tmp_path, "nursery-lane") == ["walks"]
    assert walk_level_steps(tmp_path, "world", pawn=False) == ["walks"]


@pytest.mark.parametrize("tools_ok", [True, False])
def test_a_check_fails_when_the_tools_fail(tmp_path, tools_ok):
    u = fake_unreal(tmp_path)
    u.Paths.project_dir = lambda: str(tmp_path / "unreal") + "/"
    (tmp_path / "unreal").mkdir()
    (tmp_path / "build" / "world").mkdir(parents=True)
    (tmp_path / "build" / "world" / "manifest.json").write_text("{}")
    callbacks = []
    u.register_slate_post_tick_callback = lambda cb: callbacks.append(cb) or "handle"
    u.unregister_slate_post_tick_callback = lambda h: None
    u.AssetRegistryHelpers = types.SimpleNamespace(
        get_asset_registry=lambda: types.SimpleNamespace(is_loading_assets=lambda: False))
    u.SystemLibrary.quit_editor = lambda: u.logs.append(("info", "QUIT"))
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            automation = importlib.import_module("vuckfield_ue.automation")
            automation.build_level = lambda region: "PASS"
            automation.build_world = lambda: "PASS"
            automation._world_manifest = lambda: {"world": "uckfield", "walks": [{"id": "w"}], "viewpoints": []}
            automation._load_manifest = lambda region: {"walks": [], "viewpoints": []}
            automation._after = lambda seconds: (lambda: True)

            def walk_level(level, region, m, out, pace="sprint", fast=None):
                out["walks"] = []
                if region == "world":
                    out["devtools"] = {"ok": tools_ok}
                yield lambda: True

            automation._walk_level = walk_level
            automation.run(["a"], screenshots=False, walks=True)
            suppressed = automation.devtools._state["suppressed"]
            for _ in range(50):
                callbacks[0](0.0)
                if any(m == "QUIT" for _, m in u.logs):
                    break
        finally:
            sys.path.remove(str(UE_PY))
    summary = json.loads((tmp_path / "Vuckfield" / "automation.json").read_text())
    assert suppressed == "automation"  # no overlay in the check's own Play
    assert summary["world"]["devtools"] == {"ok": tools_ok}
    assert summary["verdict"] == ("PASS" if tools_ok else "FAIL"), summary


def test_vf_py_passes_the_console_words_on(dt):
    devtools, u, scene, pc = dt
    attached(devtools, u, pc)
    u.SystemLibrary.execute_console_command(u.world, 'py vf.py go "TQ 47510 20720"', pc)
    assert (pc.pawn.loc.x, pc.pawn.loc.y) == (11000.0, 3000.0)
    assert devtools.tools().said[0] == "went to TQ 47510 20720"


# --- the review's (#168): what the owner's own Play and the rarer paths do -----------------------------------------------

def test_the_editor_installs_the_tools_at_its_start_unless_a_check_runs(dt):
    devtools, u, scene, pc = dt
    u.is_editor = lambda: False  # no menus to register: init_unreal.py's tools alone
    u.command_line = "UnrealEditor.exe vuckfield.uproject -unattended"
    runpy.run_path(str(UE_PY / "init_unreal.py"))
    assert u.registered == []
    u.command_line = "UnrealEditor.exe vuckfield.uproject"
    runpy.run_path(str(UE_PY / "init_unreal.py"))
    assert u.registered == [devtools._look]
    u.is_editor = lambda: True  # Play in the editor: the look gives the player the overlay
    pc.frame()
    assert type(pc.hud).__name__ == devtools.HUD_NAME and devtools.tools() is not None


def test_the_overlays_ground_follows_the_walker(dt):
    devtools, u, scene, pc = dt
    attached(devtools, u, pc)
    for args, x, y in ((["go", "547510", "120720"], 11000.0, 3000.0), (["go", "547195", "120740"], -20500.0, 1000.0)):
        devtools.command(args)
        pc.frame()
        drawn = [s for s, _, _ in pc.hud.texts if s.startswith("ground ")][-1]
        assert drawn.startswith(f"ground {scene.ground(x, y) / 100:.1f} m OD"), drawn


def test_the_overlays_ground_is_traced_from_the_eye(dt):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    bed = scene.ground(*RIVER_BRIDGE) - 30.0
    pc.pawn.loc = Vec(RIVER_BRIDGE[0], RIVER_BRIDGE[1], bed + 99.0)  # wading under the road bridge
    assert t.readout(fresh_ground=True)["ground_od_m"] == pytest.approx(bed / 100.0)  # the bed, not the deck above


def test_go_in_a_regions_own_level_is_in_its_frame(dt):
    devtools, u, scene, pc = dt
    u.world.get_name = lambda: "UEDPIE_0_L_a"
    attached(devtools, u, pc)
    assert devtools.command(["go", "547510", "120720"]) == "went to TQ 47510 20720"
    assert (pc.pawn.loc.x, pc.pawn.loc.y) == (1000.0, -2000.0)


def test_the_list_opens_at_the_walkers_region_below_the_overlay(dt):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    devtools.command(["go", "547195", "120740"])  # b's lane
    pc.frame()
    t.on_key("Tab")
    assert t.menu.open_rid == "b" and t.menu.at() == ("region", "b", None)
    pc.hud.rects.clear()
    pc.frame()
    assert pc.hud.rects[1][1] == pytest.approx(1080 * 0.2)


def test_a_longitude_west_of_greenwich():
    w = tiny()
    r = place.readout(w, w.world_frame(), "L_uckfield", (11000.0, 3000.0, 5000.0), (0.0, 0.0), 4900.0, None)
    r.update(lat=50.9, lon=-0.12345)
    assert place.overlay_lines(r, w)[1] == "lat 50.90000  lon 0.12345 W"


def test_the_selftests_views_skip_seams_and_views_outside_their_region():
    dtools = _devtools_alone()
    w = tiny()
    first = w.regions["a"]["viewpoints"][0]
    w.regions["a"]["viewpoints"][:0] = [
        {**first, "id": "seam-west"},                                  # a seam's view
        {**first, "id": "over-the-road", "from_bng": [547195.0, 120740.0]}]  # a's view, standing in b
    assert [(rid, vp["id"]) for rid, vp in dtools.street_views(w)] == [("a", "high-st"), ("b", "lane")]


def test_a_keys_error_is_said_and_play_goes_on(dt, monkeypatch):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)

    def broken(*a, **k):
        raise ValueError("no way")

    monkeypatch.setattr(t, "jump", broken)
    t.on_key("Tab")
    t.on_key("Down")
    t.on_key("Enter")
    assert t.said[0] == "ValueError: no way"


def test_a_commands_unexpected_error_is_said_and_logged(dt, monkeypatch):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)

    def broken(args):
        raise KeyError("k")

    monkeypatch.setattr(t, "command", broken)
    assert devtools.command(["go", "1", "2"]) == "KeyError: 'k'"
    assert any(k == "warning" and "KeyError" in m for k, m in u.logs)


def test_nowhere_to_stand_is_refused_in_words(dt, monkeypatch):
    devtools, u, scene, pc = dt
    attached(devtools, u, pc)
    monkeypatch.setattr(devtools.place, "landing", lambda *a, **k: None)
    assert devtools.command(["go", "547510", "120720"]) == "refused: no ground to stand on within 40 m of x 11000 y 3000"


def test_a_play_the_tools_cannot_start_in_warns_once(dt, monkeypatch):
    devtools, u, scene, pc = dt

    tries = []

    def missing(repo):
        tries.append(repo)
        raise FileNotFoundError("build/world/manifest.json")

    monkeypatch.setattr(devtools, "load_world", missing)
    for _ in range(5):
        devtools._look(0.0)
    warned = [m for k, m in u.logs if k == "warning" and "FileNotFoundError" in m]
    assert len(warned) == 1 and devtools.tools() is None
    assert len(tries) == 1  # not tried again twice a second for the rest of that Play
    u.playing = None  # Play ends ...
    devtools._look(0.0)
    u.playing = u.world  # ... and starts again: said again, once
    for _ in range(3):
        devtools._look(0.0)
    assert len([m for k, m in u.logs if k == "warning" and "FileNotFoundError" in m]) == 2 and len(tries) == 2


def test_the_standalone_game_finds_the_world_with_a_player(dt):
    devtools, u, scene, pc = dt
    u.is_editor = lambda: False
    other = types.SimpleNamespace(get_name=lambda: "Untitled")
    u.World = "World"
    u.ObjectIterator = lambda cls: iter([other, u.world])
    assert devtools._game_world() is u.world
    u.ObjectIterator = lambda cls: iter([other])
    assert devtools._game_world() is None


@pytest.mark.parametrize("state", list(AS_BUILT))
def test_the_water_goes_back_as_built_when_a_trace_fails(dt, state):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    water = _built_water(scene, state)

    def broken(*a):
        raise RuntimeError("trace")

    t._trace = broken
    with pytest.raises(RuntimeError):
        t._in_water(0.0, -19600.0, 0.0)
    assert _as_built(water, state)
    with pytest.raises(RuntimeError):
        t.find_water()
    assert _as_built(water, state)


@pytest.mark.parametrize("state", list(AS_BUILT))
def test_the_tools_find_the_water_whatever_its_build_and_leave_it_so(dt, state):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    water = _built_water(scene, state)
    assert not water.stops("visibility") and not water.stops("pawn")  # either way the walker wades it
    x, y = t.find_water()
    assert RIVER_Y[0] <= y <= RIVER_Y[1] and _as_built(water, state)
    assert t._probe(x, y)[0] == "water" and _as_built(water, state)


@pytest.mark.parametrize("fault", ["not put back", "blocks the walker", "blocks the walker alone"])
def test_the_selftest_fails_when_the_water_is_not_as_built_or_stops_the_walker(dt, tmp_path, monkeypatch, fault):
    devtools, u, scene, pc = dt
    water = _built_water(scene, "queries")
    if fault == "not put back":
        monkeypatch.setattr(devtools, "set_query_state", lambda comp, state: None)  # left solid to visibility
    elif fault == "blocks the walker":
        water.enabled, water.responses = "query_and_physics", {"*": "block"}  # as Unreal spawns it: BlockAll
    else:  # the pawn's channel alone: every visibility trace still passes it
        water.responses = {"*": "ignore", "pawn": "block"}
        assert water.stops("pawn") and not water.stops("visibility")
    out = {}
    drive(devtools.selftest(u.world, out, str(tmp_path / "shots")), pc)
    failed = [c["check"] for c in out["devtools"]["checks"] if not c["ok"]]
    assert "river: the water's collision as the build left it, the walker wading it" in failed
    assert out["devtools"]["ok"] is False


def test_the_water_search_finds_open_water_not_under_a_bridge(dt):
    devtools, u, scene, pc = dt
    t = attached(devtools, u, pc)
    x, y = t.find_water()
    assert scene.kind(x, y) == "terrain" and RIVER_Y[0] <= y <= RIVER_Y[1]  # the bed: the water itself is not solid
    assert scene.actors["water"].static_mesh_component.enabled == "none"
    scene.actors["water"].get_actor_bounds = lambda only: (Vec(*RIVER_BRIDGE, 5000.0), Vec(300.0, 300.0, 50.0))
    assert t.find_water() is None  # only the bridge's deck over it
    assert t.find_water(limit=1) is None


@pytest.mark.parametrize("head, status, files, want", [
    (0, "", "f" * 40, "abc1234"), (0, " M unreal/x.py\n", "f" * 40, "abc1234+"),
    (128, "", "f" * 40, "fffffff"), ("raise", "", "f" * 40, "fffffff"),  # git failed, or none: HEAD from the files
    ("raise", "", None, None)])
def test_the_report_names_the_commit_its_level_was_built_from(tmp_path, monkeypatch, head, status, files, want):
    u = fake_unreal(tmp_path)
    calls, read = [], []

    def run(args, **kw):
        calls.append(args)
        if head == "raise":
            raise OSError("no git")
        if "rev-parse" in args:
            return types.SimpleNamespace(returncode=head, stdout="abc1234\n")
        return types.SimpleNamespace(returncode=0, stdout=status)

    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            ue = importlib.import_module("vuckfield_ue")
            monkeypatch.setattr(ue.subprocess, "run", run)
            monkeypatch.setattr(ue, "_git_head", lambda root: read.append(root) or files)
            report = ue._Report("a")
        finally:
            sys.path.remove(str(UE_PY))
    assert report.data["commit"] == want
    assert all(c[:2] == ["git", "--no-optional-locks"] for c in calls)  # never the index lock
    if head == 0:
        assert calls[1][-3:] == ["status", "--porcelain", "--untracked-files=no"] and read == []
    else:
        assert read == [ue._repo_root()]


@pytest.mark.parametrize("tools_ok", [True, False])
def test_an_experiments_play_keeps_the_selftests_shots_and_verdict(tmp_path, tools_ok):
    u = fake_unreal(tmp_path)
    u.AssetRegistryHelpers = types.SimpleNamespace(
        get_asset_registry=lambda: types.SimpleNamespace(is_loading_assets=lambda: False))
    shot = tmp_path / "devtools" / "overlay-b.png"
    shot.parent.mkdir()
    shot.write_bytes(b"png")
    calls = []
    with mock.patch.dict(sys.modules, {"unreal": u}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            experiment = importlib.import_module("vuckfield_ue.experiment")
            experiment._views = lambda level, viewpoints, cameras: ("/Game/Vuckfield/L_uckfield", [], None)
            experiment._world_manifest = lambda: {"world": "uckfield", "walks": [{"id": "w"}], "viewpoints": []}

            def walk_level(level, region, manifest, out, live=False):
                calls.append((level, region, manifest["walks"], live))
                out["devtools"] = {"ok": tools_ok, "shots": [{"file": str(shot), "ok": True},
                                                             {"file": str(tmp_path / "missing.png"), "ok": False}]}
                yield lambda: True

            experiment._walk_level = walk_level
            summary = {"shots": [], "error": None}
            spec = {"level": "world", "variants": [], "out_dir": str(tmp_path / "exp"), "play": True}
            for wait in experiment._steps(spec, summary):
                assert wait()
            suppressed = experiment.devtools._state["suppressed"]
        finally:
            sys.path.remove(str(UE_PY))
    assert calls == [("/Game/Vuckfield/L_uckfield", "world", [], True)]  # the world, no walks, live
    assert suppressed == "experiment"
    assert (tmp_path / "exp" / "overlay-b.png").read_bytes() == b"png"
    assert [(s["variant"], s["ok"], s["file"]) for s in summary["shots"]] == [
        ("devtools", True, str(tmp_path / "exp" / "overlay-b.png")), ("devtools", False, None)]
    assert (summary["error"] is None) is tools_ok
