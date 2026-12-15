"""vuckfield_ue.experiment's variant syntax (the editor side is verified by running experiment.ps1)."""
import importlib
import json
import sys
import types
from types import SimpleNamespace
from unittest import mock

import pytest

from test_ue_importer_flow import PIN_COMMANDS, UE_PY, fake_cvars, fake_unreal


@pytest.fixture
def experiment(tmp_path):
    with mock.patch.dict(sys.modules, {"unreal": fake_unreal(tmp_path)}):
        sys.path.insert(0, str(UE_PY))
        try:
            for m in [m for m in sys.modules if m.startswith("vuckfield_ue")]:
                del sys.modules[m]
            yield importlib.import_module("vuckfield_ue.experiment")
        finally:
            sys.path.remove(str(UE_PY))


def test_variants_parse_into_ops(experiment):
    assert experiment.parse_variant("base") == []
    assert experiment.parse_variant("hide:crown_+cvar:r.Lumen.ScreenProbeGather.ScreenTraces=0") == [
        ("hide", "crown_"), ("cvar", "r.Lumen.ScreenProbeGather.ScreenTraces=0")]
    assert experiment.parse_variant("noshadow:/trees/+nodf:/buildings/") == [("noshadow", "/trees/"), ("nodf", "/buildings/")]
    assert experiment.parse_variant("df:/buildings/+cvar:r.DistanceFieldAO=0") == [
        ("df", "/buildings/"), ("cvar", "r.DistanceFieldAO=0")]


def test_a_property_variant_names_an_actor_and_its_property(experiment):
    assert experiment.parse_variant("prop:SkyAtmosphere.transform_mode=PLANET_TOP_AT_COMPONENT_TRANSFORM+prop:SkyAtmosphere.z=-100000") == [
        ("prop", "SkyAtmosphere.transform_mode=PLANET_TOP_AT_COMPONENT_TRANSFORM"), ("prop", "SkyAtmosphere.z=-100000")]
    assert experiment.parse_variant("prop:HeightFog.fog_inscattering_luminance=0.5,0.6,0.7") == [
        ("prop", "HeightFog.fog_inscattering_luminance=0.5,0.6,0.7")]


def test_a_material_variant_names_meshes_and_a_material(experiment):
    assert experiment.parse_variant("mat:/water/StaticMeshes/=slw") == [("mat", "/water/StaticMeshes/=slw")]
    assert experiment.parse_variant("mat:/water/=/Engine/EngineMaterials/WorldGridMaterial") == [
        ("mat", "/water/=/Engine/EngineMaterials/WorldGridMaterial")]
    assert experiment.parse_variant("hide:/water/StaticMeshes/+plane:-14600,44600.5,1648,20=slw_murky") == [
        ("hide", "/water/StaticMeshes/"), ("plane", "-14600,44600.5,1648,20=slw_murky")]
    assert experiment.parse_variant("mat:/water/=translucent+cvar:r.Lumen.TranslucencyReflections.FrontLayer.Enable=1") == [
        ("mat", "/water/=translucent"), ("cvar", "r.Lumen.TranslucencyReflections.FrontLayer.Enable=1")]


@pytest.mark.parametrize("bad", ["mat:/water/", "mat:=slw", "mat:/water/=", "mat:/water/=sl w", "mat:/water/=slw!",
                                 "plane:1,2,3=slw", "plane:1,2,3,x=slw", "plane:1,2,3,4,5=slw", "plane:1,2,3,4=",
                                 "plane:1,2,3,4"])
def test_a_typo_in_a_material_variant_is_refused(experiment, bad):
    with pytest.raises(ValueError):
        experiment.parse_variant(bad)


def test_the_materials_a_run_draws_with_are_named_once_in_first_use_order(experiment):
    ops = [experiment.parse_variant(v) for v in (
        "base", "mat:/water/=/Engine/EngineMaterials/WorldGridMaterial", "mat:/water/=slw_murky",
        "hide:/water/+plane:1,2,3,4=slw", "mat:/water/=slw_murky", "mat:/water/=opaque")]
    assert experiment.materials_named(ops) == ["slw_murky", "slw", "opaque"]
    assert experiment.materials_named([experiment.parse_variant("hide:crown_")]) == []
    with pytest.raises(ValueError, match="no experiment material 'slw_typo'"):
        experiment.materials_named([experiment.parse_variant("mat:/water/=slw_typo")])


def test_a_pcg_variant_names_meshes_and_a_preset_and_draws_with_its_material(experiment):
    assert experiment.parse_variant("pcg:/terrain/StaticMeshes/=grass") == [("pcg", "/terrain/StaticMeshes/=grass")]
    ops = [experiment.parse_variant(v) for v in (
        "base", "pcg:/terrain/=grass", "mat:/water/=slw+pcg:/terrain/=grass_dense", "mat:/water/=grass_card")]
    assert experiment.materials_named(ops) == ["grass_card", "slw"]
    assert all(p["material"] in experiment.MATERIALS for p in experiment.PCG_PRESETS.values())
    with pytest.raises(ValueError, match="no PCG preset 'grss'"):
        experiment.materials_named([experiment.parse_variant("pcg:/terrain/=grss")])


@pytest.mark.parametrize("bad", ["pcg:/terrain/", "pcg:=grass", "pcg:/terrain/=", "pcg:/terrain/=gr ass",
                                 "pcg:/terrain/=/Game/PCG_grass", "pcg:/terrain/=grass!"])
def test_a_typo_in_a_pcg_variant_is_refused(experiment, bad):
    with pytest.raises(ValueError):
        experiment.parse_variant(bad)


@pytest.mark.parametrize("card_m", [(0.15, 0.3), (0.1, 0.6)])
def test_a_card_stands_up_at_any_yaw_and_none_floats(experiment, card_m):
    r = experiment.card_ranges(card_m, jitter=0.25)
    w, h = card_m
    assert r["rotation_min"] == {"roll": 90.0, "pitch": 0.0, "yaw": 0.0}  # the plane's Y (its height) turned into Z
    assert r["rotation_max"] == {"roll": 90.0, "pitch": 0.0, "yaw": 360.0}
    assert r["scale_min"] == pytest.approx((0.75 * w, 0.75 * h, 1.0))
    assert r["scale_max"] == pytest.approx((1.25 * w, 1.25 * h, 1.0))
    assert r["offset_min"] == r["offset_max"]
    lift = r["offset_min"][2]
    assert r["offset_min"][:2] == (0.0, 0.0)
    assert lift == pytest.approx(r["scale_min"][1] * 50)  # the shortest card's foot at the ground (centred, 100 cm)
    assert lift - r["scale_max"][1] * 50 < 0  # the tallest's sinks in


def _sampler_cell(per_m2, extent_cm):
    """UE 5.8's Surface Sampler (PCGSurfaceSampler.cpp, square extents, looseness 1): (cell side, jitter) in cm."""
    cell = max(100.0 / per_m2 ** 0.5, 2 * extent_cm)
    return cell, cell - 2 * extent_cm


@pytest.mark.parametrize("per_m2", [0.25, 1.0, 4.0, 16.0, 64.0])  # a sparse wood floor to a dense meadow
def test_the_sampler_draws_the_density_asked_for_scattered(experiment, per_m2):
    assert _sampler_cell(4.0, 50.0) == (100.0, 0.0)  # the engine's default extent: 1 a square metre, in rows
    cell, jitter = _sampler_cell(per_m2, experiment.sampler_extent_cm(per_m2))
    assert 1e4 / cell ** 2 == pytest.approx(per_m2)
    assert jitter >= 0.75 * cell


def test_every_preset_draws_its_own_density(experiment):
    for p in experiment.PCG_PRESETS.values():
        cell, jitter = _sampler_cell(p["per_m2"], experiment.sampler_extent_cm(p["per_m2"]))
        assert 1e4 / cell ** 2 == pytest.approx(p["per_m2"]) and jitter > 0


def test_generation_is_done_once_the_instances_stop_changing(experiment):
    now = [100.0]
    counts = iter([0, 0, 500, 1200, 1200, 1200, 1200, 1200, 1200])
    rec = {}
    done = experiment.settled(lambda: next(counts), rec, timeout_s=60, stable_s=1.0, poll_s=0.5, clock=lambda: now[0])
    ticks = 0
    while not done():
        ticks += 1
        now[0] += 0.25  # four ticks a second: every other one polls
        assert ticks < 100, "never done"
    assert rec["pcg_instances"] == 1200
    assert rec["pcg_s"] == 1.5  # the count last changed at the poll 1.5 s in
    assert now[0] - 100.0 == 2.5  # ... and held for stable_s
    assert rec["pcg_frames"] == ticks + 1 and not rec["pcg_timed_out"]


def test_generation_that_never_starts_or_never_settles_times_out(experiment):
    for series in (lambda k: 0, lambda k: k):  # nothing spawned; a count that keeps changing
        now, k, rec = [0.0], [0], {}

        def count():
            k[0] += 1
            return series(k[0])
        done = experiment.settled(count, rec, timeout_s=5, stable_s=1.0, poll_s=0.5, clock=lambda: now[0])
        while not done():
            now[0] += 0.5
            assert now[0] < 50, "never timed out"
        assert rec["pcg_timed_out"] and now[0] == 5.0


# --- #159's graph (D159.3): a recording fake of the PCG API, and an evaluator of the graph the code wires ----------------

class Props:
    """A settings object or struct: editor properties as set. A struct property (the ray's query, a body instance)
    comes out as a copy, to be set back; an object property (the spawner's mesh selector) as itself."""
    STRUCTS = ("query", "body")

    def __init__(self, kind, **props):
        self.kind, self.props = kind, dict(props)

    def set_editor_property(self, name, value):
        self.props[name] = value

    def get_editor_property(self, name):
        v = self.props[name]
        return Props(v.kind, **v.props) if isinstance(v, Props) and v.kind in self.STRUCTS else v


class Selector:
    """PCGAttributePropertyInputSelector: '@Last' until an attribute is named."""

    def __init__(self):
        self.name = "@Last"

    def set_attribute_name(self, name, reset_extra_names=True):
        self.name = str(name)
        return True


class Graph:
    def __init__(self):
        self.nodes, self.edges, self.props = {}, [], {}

    def set_editor_property(self, name, value):
        self.props[name] = value

    def get_editor_property(self, name):
        return self.props[name]

    def add_node_of_type(self, cls):
        settings = cls()
        node = f"n{len(self.nodes)}"
        self.nodes[node] = settings
        return node, settings

    def add_edge(self, a, out_pin, b, in_pin):
        self.edges.append((a, out_pin, b, in_pin))
        return b

    def get_all_edges(self):
        return list(self.edges)

    def force_notification_for_editor(self):
        pass

    def get_path_name(self):
        return "/Game/VuckfieldExperiment/PCG_x"


def fake_pcg(u):
    """The PCG classes and enums _pcg_graph uses, on the fake unreal; returns the list of graphs it makes."""
    graphs = []

    def settings(kind, **props):
        return type(kind, (Props,), {"__init__": lambda self: Props.__init__(self, kind, **props)})

    u.PCGWorldRayHitSettings = settings("ray", query_params=Props(
        "query", override_default_params=False, ray_origin=None, ray_direction=None, ray_length=None,
        ignore_pcg_hits=False, get_reference_to_actor_hit=False, actor_tag_filter="NONE", actor_tags_list=""))
    u.PCGSurfaceSamplerSettings = settings("sampler")
    u.PCGAttributeFilteringSettings = settings("filter", operator="GREATER", target_attribute=Selector(),
                                               threshold_attribute=Selector(), use_constant_threshold=False,
                                               use_spatial_query=True)
    u.PCGTransformPointsSettings = settings("transform")
    u.PCGStaticMeshSpawnerSettings = settings("spawner", mesh_selector_parameters=Props("selector"))
    u.PCGSoftISMComponentDescriptor = lambda: Props("descriptor", use_default_collision=True, body_instance=Props(
        "body", collision_profile_name="BlockAll", collision_enabled="QUERY_AND_PHYSICS"))
    u.PCGMeshSelectorWeightedEntry = lambda weight=1: Props("entry", weight=weight)
    u.PCGAttributePropertyInputSelector = Selector
    u.PCGWorldQueryFilter = types.SimpleNamespace(NONE="NONE", REQUIRE="REQUIRE", EXCLUDE="EXCLUDE")
    u.PCGAttributeFilterOperator = types.SimpleNamespace(**{k: k for k in (
        "GREATER", "GREATER_OR_EQUAL", "LESSER", "LESSER_OR_EQUAL", "EQUAL", "NOT_EQUAL", "SUBSTRING", "MATCHES")})
    u.PCGHiGenGrid = types.SimpleNamespace(GRID32="GRID32")
    u.PCGGraph, u.PCGGraphFactory = Graph, lambda: None
    u.CollisionEnabled = types.SimpleNamespace(NO_COLLISION="NO_COLLISION", QUERY_ONLY="QUERY_ONLY",
                                               QUERY_AND_PHYSICS="QUERY_AND_PHYSICS")
    u.Vector = lambda *a: tuple(a)
    u.Rotator = lambda **kw: kw
    u.load_asset = lambda path: path
    u.EditorAssetLibrary = types.SimpleNamespace(does_asset_exist=lambda p: False)

    def create_asset(name, folder, cls, factory):
        graphs.append(cls())
        return graphs[-1]
    u.AssetToolsHelpers = types.SimpleNamespace(get_asset_tools=lambda: types.SimpleNamespace(create_asset=create_asset))
    return graphs


GROUND = "VuckfieldGround"
# What a ray straight down meets at each spot, top first: (actor, its tags). Only what collides: a tree's crown has no
# collision (the trunk has), so the ground under a crown is the first hit there; water is solid to object queries.
SPOTS = {
    "lawn": [("terrain_0", {GROUND})],
    "under a crown": [("terrain_0", {GROUND})],
    "path": [("roads_0", set()), ("terrain_0", {GROUND})],
    "front step": [("buildings_0", set()), ("terrain_0", {GROUND})],
    "parked car": [("car_3", set()), ("terrain_0", {GROUND})],
    "river": [("water_0", set()), ("terrain_0", {GROUND})],
    "hedge": [("hedges_0", set()), ("terrain_0", {GROUND})],
}


def _ray_hit(q, spot):
    """The hit a PCG World Ray Hit query keeps at a spot (PCGWorldQueryHelpers.FilterRayHitResults: the first hit that
    passes its filters), as a point's attributes; None for no hit."""
    assert q["override_default_params"] and q["ray_direction"] == (0.0, 0.0, -1.0)
    for actor, tags in SPOTS[spot]:
        if q["actor_tag_filter"] == "REQUIRE" and q["actor_tags_list"] not in tags:
            continue
        if q["actor_tag_filter"] == "EXCLUDE" and q["actor_tags_list"] in tags:
            continue
        return {"spot": spot, **({"ActorReference": actor} if q["get_reference_to_actor_hit"] else {})}
    return None


def evaluate_graph(g, spots=tuple(SPOTS)):
    """The spots the graph's spawner puts a card on. Each node computes what its settings say (the few node kinds
    _pcg_graph uses), fed by the edges into it; a pin name the node has not is an error, as PCG's add_edge leaves it
    unconnected."""
    into = {}
    for a, out_pin, b, in_pin in g.edges:
        into.setdefault(b, {})[in_pin] = (a, out_pin)
    out_pins = {"ray": {"Out"}, "sampler": {"Out"}, "filter": {"InsideFilter", "OutsideFilter"}, "transform": {"Out"}}

    def run(node, pin):
        s = g.nodes[node]
        assert pin in out_pins[s.kind], f"{s.kind} has no output pin {pin!r}"
        src = into.get(node, {})
        if s.kind == "ray":
            return ("surface", s.props["query_params"].props)
        if s.kind == "sampler":
            kind, q = run(*src["Surface"])
            assert kind == "surface"
            return [p for p in (_ray_hit(q, spot) for spot in spots) if p is not None]
        if s.kind == "filter":
            points = run(*src["In"])
            kind, q = run(*src["Filter"])  # spatial data: sampled at each point (use_spatial_query)
            assert kind == "surface" and not s.props["use_constant_threshold"]
            target, threshold = s.props["target_attribute"].name, s.props["threshold_attribute"].name
            op = {"EQUAL": lambda a, b: a == b, "NOT_EQUAL": lambda a, b: a != b}[s.props["operator"]]
            inside = []
            for p in points:
                t = _ray_hit(q, p["spot"])
                if t is None:  # a failed sample skips the test: the point is kept (PCGAttributeFilter.cpp)
                    inside.append(p)
                    continue
                if target not in p or threshold not in t:  # the engine warns and passes everything inside
                    return points if pin == "InsideFilter" else []  # (PCGAttributeFilter.cpp): looks like grass_any
                if op(p[target], t[threshold]):
                    inside.append(p)
            return inside if pin == "InsideFilter" else [p for p in points if p not in inside]
        if s.kind == "transform":
            return run(*src["In"])
        raise AssertionError(s.kind)

    spawner = [n for n, s in g.nodes.items() if s.kind == "spawner"]
    assert len(spawner) == 1
    return sorted(p["spot"] for p in run(*into[spawner[0]]["In"]))


@pytest.fixture
def pcg(experiment, monkeypatch):
    graphs = fake_pcg(experiment.unreal)
    monkeypatch.setattr(experiment, "_BUILT", {"grass_card": "M_grass_card"})
    return experiment, graphs


def test_the_second_ray_drops_every_point_whose_first_hit_is_not_the_ground(pcg):
    experiment, graphs = pcg
    experiment._pcg_graph("grass")
    assert evaluate_graph(graphs[-1]) == ["lawn", "under a crown"]


def test_without_the_second_ray_every_point_on_the_ground_grows_a_card(pcg):
    experiment, graphs = pcg
    experiment._pcg_graph("grass_any")
    assert evaluate_graph(graphs[-1]) == sorted(SPOTS)  # paths, steps, cars, the river bed and hedges too
    assert not any(s.kind == "filter" for s in graphs[-1].nodes.values())


@pytest.mark.parametrize("preset", ["grass", "grass_dense", "grass_any"])
def test_both_rays_start_over_the_town_and_ignore_the_cards(pcg, preset):
    experiment, graphs = pcg
    _, info = experiment._pcg_graph(preset)
    rays = [s.props["query_params"].props for s in graphs[-1].nodes.values() if s.kind == "ray"]
    assert len(rays) == (2 if experiment.PCG_PRESETS[preset]["drop_drawn"] else 1)
    assert sorted(q["actor_tag_filter"] for q in rays) == (["NONE", "REQUIRE"] if len(rays) == 2 else ["REQUIRE"])
    for q in rays:
        assert q["override_default_params"] and q["ignore_pcg_hits"] and q["get_reference_to_actor_hit"]
        top, length = q["ray_origin"][2], q["ray_length"]
        assert q["ray_origin"][:2] == (0.0, 0.0) and q["ray_direction"] == (0.0, 0.0, -1.0)
        assert top >= 30000.0  # 300 m OD: over the town's highest ground (~100 m) and its tallest spire
        assert top - length <= 0.0  # down past Ordnance Datum: under its lowest ground (~20 m)
        if q["actor_tag_filter"] == "REQUIRE":
            assert q["actor_tags_list"] == GROUND == experiment.GROUND_TAG
    assert info["edges"] == len(experiment.graph_edges(experiment.PCG_PRESETS[preset]["drop_drawn"]))


def test_nothing_collides_with_a_card(pcg):
    experiment, graphs = pcg
    experiment._pcg_graph("grass")
    (spawner,) = [s for s in graphs[-1].nodes.values() if s.kind == "spawner"]
    entry = spawner.props["mesh_selector_parameters"].props["mesh_entries"][0]
    d = entry.props["descriptor"].props
    assert d["use_default_collision"] is False  # else the card mesh's own collision (BlockAll) comes back
    body = d["body_instance"].props
    assert body["collision_enabled"] == "NO_COLLISION" and body["collision_profile_name"] == "NoCollision"
    assert d["cast_shadow"] is False and d["instance_end_cull_distance"] == 6000


def test_a_graph_with_an_unconnected_edge_is_refused(pcg, monkeypatch):
    experiment, graphs = pcg
    monkeypatch.setattr(Graph, "get_all_edges", lambda self: self.edges[:-1])  # add_edge only logs a wrong pin
    with pytest.raises(RuntimeError, match="4 of 5 edges connected"):
        experiment._pcg_graph("grass")


@pytest.mark.parametrize("hit, foot, want", [
    ((True, 1000.0, "terrain"), 1000.0, "ground"), ((True, 1004.0, "terrain"), 1000.0, "ground"),
    ((True, 1006.0, "terrain"), 1000.0, "ground-off"), ((True, 990.0, "terrain"), 1000.0, "ground-off"),
    ((False, 1000.0, "roads"), 1000.0, "roads"), ((False, 1300.0, "cars"), 1000.0, "cars"), (None, 1000.0, "nothing")])
def test_a_card_stands_on_the_ground_or_on_what_its_first_hit_names(experiment, hit, foot, want):
    assert experiment.foot_on(hit, foot) == want


@pytest.mark.parametrize("path, key", [
    ("/Game/Vuckfield/Regions/west_park/roads/ab12/StaticMeshes/Roads_0.Roads_0", "roads"),
    ("/Game/Vuckfield/Regions/west_park/hedges/ab12/StaticMeshes/hedges.hedges", "hedges"),
    ("/Game/Vuckfield/World/surround/0123/StaticMeshes/surround_3.surround_3", "surround"),
    ("/Game/Vuckfield/Cars/SM_car_body.SM_car_body", "SM_car_body"), (None, "?")])
def test_a_hit_is_named_by_its_region_file(experiment, path, key):
    assert experiment.file_key(path) == key


def test_m_water_is_murky_and_its_coefficients_sum_to_its_extinction(experiment):
    w = experiment.water
    s, a = w.coefficients()
    assert [x + y for x, y in zip(s, a)] == pytest.approx([e / 100 for e in w.EXTINCTION_PER_M])
    assert min(w.EXTINCTION_PER_M) >= 20.0  # the owner's murky river: the 0.15 m bed hidden (D156.1)
    assert w.EXTINCTION_PER_M[2] > w.EXTINCTION_PER_M[0]  # blue absorbed fastest: brown-green
    assert all(x > 0 for x in s + a) and all(x < y for x, y in zip(s, a))  # a dark river: absorption leads
    assert s == pytest.approx([x * e / 100 for x, e in zip(w.ALBEDO, w.EXTINCTION_PER_M)])


@pytest.mark.parametrize("colour, flow", [
    ((0.5, 0.5, 0.0), (0.0, 0.0)),  # still water: the wind only
    ((0.0, 0.5, 0.4), (-0.4, 0.0)),  # a river flowing west at 0.4 m/s (town's D156.2)
    ((0.5, 1.0, 0.3), (0.0, 0.3)),  # a stream flowing south
    ((1.0, 0.5, 0.15), (0.15, 0.0)),  # a ditch flowing east
])
def test_the_flow_decodes_town_s_colour_east_and_south_in_metres_a_second(experiment, colour, flow):
    w = experiment.water
    assert w.flow_m_s(colour, speed_scale=1.0, wind=(0.0, 0.0)) == pytest.approx(flow)
    windy = w.flow_m_s(colour)
    assert windy == pytest.approx((flow[0] + w.WIND_M_S[0], flow[1] + w.WIND_M_S[1]))
    assert w.flow_m_s(colour, speed_scale=2.0, wind=(0.0, 0.0)) == pytest.approx((2 * flow[0], 2 * flow[1]))


def test_still_water_drifts_slower_than_any_flowing_water(experiment):
    w = experiment.water
    drift = sum(v * v for v in w.flow_m_s((0.5, 0.5, 0.0))) ** 0.5
    assert 0 < drift < 0.1 < 0.15  # moving, yet slower than a ditch's 0.15 m/s
    assert w.DEFAULTS[w.SPEED_SCALE] == 1.0
    # the parameter Interchange fills from a glTF normalTexture: textures' map in water.glb then drops straight in
    assert w.NORMAL == sys.modules["vuckfield_ue"].GLTF_MAPS["normalTexture"]


@pytest.mark.parametrize("blue, colour", [(0.4, (0.0, 1.0, 0.0)), (0.665, (1.0, 0.0, 0.0)), (0.0, (0.0, 0.0, 1.0)),
                                          (0.15, (0.0, 0.0, 1.0)), (0.3, (0.0, 1.0, 0.0))])
def test_the_probe_tells_a_river_read_as_written_from_one_read_as_srgb(experiment, blue, colour):
    # a river's 0.4 m/s: 0.4 as written, 0.665 if the material read the sRGB-encoded byte; a pond's 0 stays 0
    assert experiment.probe_colour(blue) == colour


@pytest.mark.parametrize("good", ["glb:town-centre/water", "glb:west-park/terrain", "glb:town-centre/landmark_0"])
def test_a_glb_variant_names_a_region_and_a_file(experiment, good):
    assert experiment.parse_variant(good) == [("glb", good[4:])]


@pytest.mark.parametrize("bad", ["glb:", "glb:town-centre", "glb:/water", "glb:town-centre/", "glb:Town/water",
                                 "glb:town-centre/water/x", "glb:town-centre/water=1"])
def test_a_typo_in_a_glb_variant_is_refused(experiment, bad):
    with pytest.raises(ValueError):
        experiment.parse_variant(bad)


def test_water_coefficients_split_the_extinction_by_the_albedo_per_cm(experiment):
    scattering, absorption = experiment.water_coefficients((3.0, 3.0, 3.5), albedo=(0.2, 0.1, 0.0))
    assert scattering == pytest.approx([0.006, 0.003, 0.0])
    assert absorption == pytest.approx([0.024, 0.027, 0.035])
    for name, (_, shading, settings) in experiment.MATERIALS.items():  # every water candidate: a murky river
        if shading == "water":
            s, a = experiment.water_coefficients(settings["extinction"])
            assert all(x > 0 for x in s + a), name
            assert [x + y for x, y in zip(s, a)] == pytest.approx([e / 100 for e in settings["extinction"]])


def test_a_material_variant_draws_every_slot_and_its_undo_puts_each_back(experiment, monkeypatch):
    class Comp:
        def __init__(self, *slots):
            self.slots = list(slots)

        def get_num_materials(self):
            return len(self.slots)

        def get_material(self, i):
            return self.slots[i]

        def set_material(self, i, m):
            self.slots[i] = m

    a, b = Comp("M_water"), Comp("M_a", "M_b")
    monkeypatch.setattr(experiment, "_components", lambda text: [a, b] if text == "/water/" else [])
    monkeypatch.setattr(experiment, "_BUILT", {"slw": "M_slw"})
    undo = experiment._apply("mat", "/water/=slw")
    assert (a.slots, b.slots) == (["M_slw"], ["M_slw", "M_slw"])
    undo()
    assert (a.slots, b.slots) == (["M_water"], ["M_a", "M_b"])


@pytest.mark.parametrize("bad", ["hid:crown_", "hide:", "cvar:r.X", "base:x", "", "prop:HeightFog=1",
                                 "prop:HeightFog.fog_density", "prop:.fog_density=1"])
def test_a_typo_in_a_variant_is_refused(experiment, bad):
    with pytest.raises(ValueError):
        experiment.parse_variant(bad)


def test_a_property_undo_restores_a_struct_that_reads_through_to_the_property(experiment, monkeypatch):
    u = experiment.unreal

    class Struct:  # like unreal.StructBase as get_editor_property hands it out: a view of the component's own value
        def __init__(self, **fields):
            self.__dict__.update(fields)

        def copy(self):
            return type(self)(**self.__dict__)

    class LinearColor(Struct):
        pass

    monkeypatch.setattr(u, "StructBase", Struct, raising=False)
    monkeypatch.setattr(u, "LinearColor", LinearColor)
    monkeypatch.setattr(u, "EnumBase", type("EnumBase", (), {}), raising=False)
    monkeypatch.setattr(u, "Color", type("Color", (), {}), raising=False)
    fog = LinearColor(r=0.447, g=0.638, b=1.0, a=1.0)
    comp = SimpleNamespace(get_editor_property=lambda name: fog,
                           set_editor_property=lambda name, value: fog.__dict__.update(value.__dict__))  # in place
    monkeypatch.setattr(experiment, "_actor", lambda label: SimpleNamespace(get_editor_property=lambda n: comp))
    undo = experiment._prop("HeightFog.fog_inscattering_luminance=3,0.1,0.1")
    assert (fog.r, fog.g, fog.b) == (3, 0.1, 0.1)
    undo()
    assert (fog.r, fog.g, fog.b, fog.a) == (0.447, 0.638, 1.0, 1.0)


def test_variant_names_make_safe_file_names(experiment):
    assert experiment.slug("noshadow:crown_+cvar:r.Shadow.Virtual.Enable=0") == "noshadow_crown_cvar_r.Shadow.Virtual.Enable_0"
    assert experiment.slug("base") == "base"


def test_an_experiment_pins_the_screen_percentage_as_a_check_does(experiment, tmp_path):
    u, ran = sys.modules["unreal"], []
    fake_cvars(u, ran)
    ticks = []
    u.register_slate_post_tick_callback = lambda cb: ticks.append(cb) or "handle"
    u.unregister_slate_post_tick_callback = lambda h: None
    u.SystemLibrary.quit_editor = lambda: None
    experiment._steps = lambda spec, summary: iter(())
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"name": "t", "level": "world", "variants": ["base"], "viewpoints": [],
                                "out_dir": str(tmp_path / "exp")}))
    experiment.run(str(spec))
    assert ran == PIN_COMMANDS  # D128.1: before its first step (the steps start on the first tick)
    ticks[0](0.0)  # no steps: the experiment finishes and writes its summary
    summary = json.loads((tmp_path / "exp" / "summary.json").read_text())
    assert summary["screen_percentage"]["r.Editor.Viewport.ScreenPercentage"] == [100.0, 100.0]


# --- the cards' footing count (_pcg_feet, D159.3): an object query straight down over each card's foot -----------------

class SceneMesh:
    def __init__(self, path):
        self.path = path

    def get_path_name(self):
        return self.path


class SceneActor:
    def __init__(self, name, ground=False):
        self.name, self.tags = name, (["VuckfieldGround"] if ground else [])

    def get_editor_property(self, name):
        assert name == "tags"
        return list(self.tags)

    def get_path_name(self):
        return self.name


def scene_component(u):
    class SceneComp(u.StaticMeshComponent):
        """A placed mesh's component: collision as Unreal spawns it (BlockAll), or as given."""

        def __init__(self, path, collision="query_and_physics", object_type="world_static", responses=None):
            self.mesh, self.collision, self.object_type = SceneMesh(path), collision, object_type
            self.responses = dict(responses or {"*": "block"})
            self.default_collision = True  # as AStaticMeshActor spawns it: its mesh's profile (#185)

        def get_editor_property(self, name):
            assert name in ("static_mesh", "use_default_collision")
            return self.mesh if name == "static_mesh" else self.default_collision

        def set_editor_property(self, name, value):
            assert name == "use_default_collision"
            self.default_collision = value

        def set_collision_enabled(self, v):
            self.collision = v

        def get_collision_enabled(self):
            return self.collision

        def set_collision_object_type(self, v):
            self.object_type = v

        def get_collision_object_type(self):
            return self.object_type

        def set_collision_response_to_all_channels(self, r):
            self.responses = {"*": r}

        def set_collision_response_to_channel(self, ch, r):
            self.responses[ch] = r

        def get_collision_response_to_channel(self, ch):
            return self.responses.get(ch, self.responses["*"])
    return SceneComp


class Cards:
    """The spawner's instanced component: one card per foot, lifted by LIFT."""

    def __init__(self, feet, lift):
        self.feet, self.lift = feet, lift

    def get_instance_count(self):
        return len(self.feet)

    def get_instance_transform(self, i, world_space):
        assert world_space
        x, y, z = self.feet[i]
        return SimpleNamespace(translation=SimpleNamespace(x=x, y=y, z=z + self.lift))

    def get_collision_enabled(self):
        return "none"


LIFT = 2.0
REG = "/Game/Vuckfield/Regions/West_Park"


@pytest.fixture
def feet(experiment, monkeypatch):
    """A column of things at each spot, top first; an object query for WorldStatic meets a component whose collision
    takes queries and whose object type is WorldStatic, whatever its responses (Chaos's ObjectTypeNarrowFilter)."""
    u = experiment.unreal
    monkeypatch.setattr(u, "StaticMeshComponent", type("StaticMeshComponent", (), {}), raising=False)
    monkeypatch.setattr(u, "ObjectTypeQuery", SimpleNamespace(ECC_WORLD_STATIC="world_static"), raising=False)
    Comp = scene_component(u)
    terrain, car, roads, holder = (SceneActor("terrain", ground=True), SceneActor("car"), SceneActor("roads"),
                                   SceneActor("cards"))
    water = Comp(f"{REG}/water/h/StaticMeshes/water", collision="none")  # as built before D159.3: BlockAll, unqueried
    neighbour = SceneActor("new-town terrain", ground=True)
    columns = {
        (0, 0): [(102.0, holder, Comp("/Engine/BasicShapes/Plane")), (100.0, terrain, Comp(f"{REG}/terrain/h/t"))],
        (1, 0): [(100.0, terrain, Comp(f"{REG}/terrain/h/t")), (95.0, roads, Comp(f"{REG}/roads/h/r"))],  # through
        (2, 0): [(150.0, car, Comp(f"{REG}/cars/h/c")), (100.0, terrain, Comp(f"{REG}/terrain/h/t"))],
        (3, 0): [(50.0, SceneActor("water"), water), (0.0, terrain, Comp(f"{REG}/terrain/h/t"))],  # the river's bed
        # a card 10 cm under the ground, over paving 10 cm under it: off the ground, so not counted over the paving
        (4, 0): [(140.0, terrain, Comp(f"{REG}/terrain/h/t")), (120.0, roads, Comp(f"{REG}/roads/h/r"))],
        (5, 0): [(100.0, terrain, Comp(f"{REG}/terrain/h/t")), (60.0, roads, Comp(f"{REG}/roads/h/r"))],  # deep
        (6, 0): [(100.0, terrain, Comp(f"{REG}/terrain/h/t")),  # a neighbour's ground under, at a seam: not drawn
                 (90.0, neighbour, Comp("/Game/Vuckfield/Regions/New_Town/terrain/h/t"))],
    }
    traces = []

    def trace(world, start, end, types_, complex_, ignore, draw, ignore_self):
        assert types_ == ["world_static"] and start.z > end.z and (start.x, start.y) == (end.x, end.y)
        traces.append((start.z, end.z))
        for z, actor, comp in columns.get((start.x, start.y), []):
            if end.z <= z <= start.z and actor not in ignore and comp.collision in ("query", "query_and_physics") \
                    and comp.object_type == "world_static":
                return SimpleNamespace(to_tuple=lambda z=z, a=actor, c=comp: (
                    True, False, 0.0, 0.0, None, SimpleNamespace(z=z), None, None, None, a, c, None))
        return None
    u.SystemLibrary.line_trace_single_for_objects = trace
    monkeypatch.setattr(experiment, "_world", lambda: "world")
    monkeypatch.setattr(experiment, "_components",
                        lambda text: [c for col in columns.values() for _, _, c in col if text in c.mesh.path])
    spots = [(0, 0, 100.0), (1, 0, 100.0), (2, 0, 100.0), (3, 0, 0.0), (4, 0, 130.0), (5, 0, 100.0), (6, 0, 100.0)]
    monkeypatch.setattr(experiment, "_card_components", lambda: [(holder, Cards(spots, LIFT))])
    return experiment, water, traces


def test_each_card_is_named_by_what_its_first_hit_from_above_is(feet):
    experiment, water, _ = feet
    out = experiment._pcg_feet(LIFT)
    # the lawn (its own holder ignored), the ground through the paving, under a car, the river's bed (the water solid
    # to the count as the importer leaves it), a card off the ground, the ground over deep paving, over a neighbour's
    assert out["on"] == {"ground": 4, "cars": 1, "water": 1, "ground-off": 1}
    assert (out["cards"], out["checked"], out["stride"]) == (7, 7, 1)
    assert out["card_collision"] == ["none"]


def test_a_card_on_the_ground_over_paving_within_reach_is_counted_as_over_it(feet):
    experiment, _, traces = feet
    out = experiment._pcg_feet(LIFT)
    assert out["over"] == {"roads": 1}  # 5 cm under the foot; 40 cm is past UNDER_CM; nor a card off the ground or
    # a neighbour's ground
    assert (100.0, 100.0 - experiment.UNDER_CM) in traces  # from the foot down


def test_the_count_leaves_the_water_as_it_found_it(feet):
    experiment, water, _ = feet
    before = experiment.query_state(water)
    experiment._pcg_feet(LIFT)
    assert experiment.query_state(water) == before and water.collision == "none"


def test_a_stride_checks_every_nth_card_once_there_are_more_than_feet_max(feet, monkeypatch):
    experiment, _, _ = feet
    monkeypatch.setattr(experiment, "FEET_MAX", 4)
    out = experiment._pcg_feet(LIFT)
    assert (out["cards"], out["stride"], out["checked"]) == (7, 2, 3)


@pytest.mark.parametrize("found", [True, False])  # a level built before #185 (its mesh's profile), and since
def test_the_solid_water_undo_puts_each_water_back(feet, found):
    experiment, water, _ = feet
    water.default_collision = found
    before = experiment.query_state(water)
    undo = experiment._solid_water()
    assert experiment.query_state(water) == ("query", "world_static", "ignore", "ignore")
    assert water.default_collision is False  # as the importer leaves it since #185
    undo()
    assert experiment.query_state(water) == before
    assert water.default_collision is found  # the level's own, as found


def _reload_run(experiment, monkeypatch, waters=1, refuse=(), play_waters=None):
    """_reload on a fake level of a building and `waters` waters, whose every component registers at each load and at
    Play (FakeComponent.register: its mesh's BlockAll back while use_default_collision is set, #185); returns
    (summary, events). refuse: the waters whose use_default_collision write is lost; play_waters: Play's own copies of
    the waters, each "solid" (as the importer leaves it) or "blocking", in place of the level's."""
    from test_ue_importer_flow import FakeComponent
    u = experiment.unreal

    class Comp(FakeComponent):
        def __init__(self, owner, path):
            super().__init__()
            self.owner, self.props["static_mesh"] = owner, SceneMesh(path)

        def get_owner(self):
            return self.owner

        def get_collision_profile_name(self):
            return "BlockAll" if self.props["use_default_collision"] else "Custom"

    class Actor:
        def __init__(self, label, path):
            self.label, self.static_mesh_component = label, Comp(self, path)

        def get_actor_label(self):
            return self.label

        def get_components_by_class(self, cls):
            return [self.static_mesh_component]

    def water(i):
        return Actor(f"water_{i}", f"{REG}/water/h/StaticMeshes/w{i}")

    scene = [Actor("buildings_0", f"{REG}/buildings/h/StaticMeshes/b")] + [water(i) for i in range(waters)]
    for i in refuse:
        scene[1 + i].static_mesh_component.ignore = ("use_default_collision",)
    played = scene
    if play_waters is not None:
        played = [scene[0]]
        for i, kind in enumerate(play_waters):
            played.append(water(i))
            if kind == "solid":
                experiment.solid_to_queries(played[-1].static_mesh_component)
    events, play = [], {"on": False}

    def register_all():
        for a in {id(a): a for a in scene + played}.values():
            a.static_mesh_component.register()

    def load_level(path):
        events.append(("load", path))
        register_all()
        return True

    def begin_play():
        events.append("play")
        play["on"] = True
        register_all()  # Play's world registers its copies

    les = u.get_editor_subsystem(u.LevelEditorSubsystem)
    for name, fn in (("load_level", load_level), ("save_current_level", lambda: events.append("save") or True),
                     ("editor_request_begin_play", begin_play),
                     ("editor_request_end_play", lambda: play.update(on=False)),
                     ("is_in_play_in_editor", lambda: play["on"])):
        monkeypatch.setattr(les, name, fn, raising=False)
    monkeypatch.setattr(u.get_editor_subsystem(u.EditorActorSubsystem), "get_all_level_actors", lambda: scene)
    monkeypatch.setattr(u, "StaticMeshComponent", "StaticMeshComponent", raising=False)
    monkeypatch.setattr(u, "StaticMeshActor", "StaticMeshActor", raising=False)
    monkeypatch.setattr(u, "GameplayStatics", SimpleNamespace(
        get_all_actors_of_class=lambda world, cls: played if cls == "StaticMeshActor" else []), raising=False)
    monkeypatch.setattr(u, "SystemLibrary", SimpleNamespace(collect_garbage=lambda: events.append("gc")),
                        raising=False)
    monkeypatch.setattr(experiment, "_after", lambda s: (lambda: True))
    summary = {"shots": []}
    for wait in experiment._reload("/Game/L_west_park", "/buildings/", summary):
        for _ in range(3):
            if wait():
                break
        else:
            raise AssertionError("a wait never ended")
    return summary, events


def test_reload_reads_the_water_through_a_save_and_a_load_and_in_play(experiment, monkeypatch):
    summary, events = _reload_run(experiment, monkeypatch)
    rec = summary["reload"]
    assert events == [("load", "/Game/L_west_park"), "save", ("load", experiment.QUIET_LEVEL), "gc",
                      ("load", "/Game/L_west_park"), "play"]
    water = ("query", "world_static", "ignore", "ignore")
    assert [r["state"] for r in rec["water loaded"]] == [str(("query_and_physics", "world_static", "block", "block"))]
    for tag in ("water set", "water reloaded", "water in Play"):
        assert [(r["actor"], r["state"], r["use_default_collision"]) for r in rec[tag]] == [
            ("water_0", str(water), False)], tag
    # the control, set the old way: no collision until the load gives it its mesh's BlockAll back
    assert [r["state"] for r in rec["control set"]] == [str(("none", "world_static", "block", "block"))]
    assert [r["state"] for r in rec["control reloaded"]] == [str(("query_and_physics", "world_static", "block",
                                                                   "block"))]
    assert rec["ok"] is True and summary["shots"] == [{"view": "reload", "index": 0, "variant": "reload",
                                                       "file": None, "ok": True}]


def test_reload_fails_a_water_set_the_old_way(experiment, monkeypatch):
    def old_way(comp):  # before #185: the mesh's profile kept
        comp.set_collision_object_type(experiment.unreal.CollisionChannel.ECC_WORLD_STATIC)
        comp.set_collision_response_to_all_channels(experiment.unreal.CollisionResponseType.ECR_IGNORE)
        comp.set_collision_enabled(experiment.unreal.CollisionEnabled.QUERY_ONLY)
    monkeypatch.setattr(experiment, "solid_to_queries", old_way)
    summary, _ = _reload_run(experiment, monkeypatch)
    assert [r["solid_to_queries_alone"] for r in summary["reload"]["water reloaded"]] == [False]
    assert summary["reload"]["ok"] is False and summary["shots"][0]["ok"] is False


@pytest.mark.parametrize("kw, reloaded, in_play", [
    ({"play_waters": ["blocking"]}, [True], [False]),            # held in the editor, lost in Play's world
    ({"refuse": (0,), "play_waters": ["solid"]}, [False], [True]),  # lost at the load, Play's copy as asked
    ({"waters": 0}, [], []),                                     # no water read at all: nothing shown
    ({"waters": 2, "refuse": (1,)}, [True, False], [True, False]),  # one water of two lost
])
def test_reload_passes_only_every_water_held_after_the_load_and_in_play(experiment, monkeypatch, kw, reloaded,
                                                                         in_play):
    summary, _ = _reload_run(experiment, monkeypatch, **kw)
    rec = summary["reload"]
    assert [r["solid_to_queries_alone"] for r in rec["water reloaded"]] == reloaded
    assert [r["solid_to_queries_alone"] for r in rec["water in Play"]] == in_play
    assert rec["ok"] is False and summary["shots"][0]["ok"] is False
