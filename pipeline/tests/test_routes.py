import json
from pathlib import Path

import numpy as np
import pytest

from vuckfield import bridges, meshes, routes
from vuckfield.osm import Way
from vuckfield.region import Region

import regions  # tests/regions.py: real-data tests need locally built regions (D17)

ROOT = Path(__file__).resolve().parents[2]


class Flat:
    def sample(self, e, n):
        return np.full(np.shape(e), 10.0) if np.ndim(e) else 10.0


def region(walks=(), start_view=None, landmarks=()):
    return Region(id="t", name="t", min_e=0, min_n=0, max_e=300, max_n=300, origin_e=150, origin_n=150,
                  mesh_spacing_m=2.0, walks=list(walks), start_view=start_view, landmarks=list(landmarks))


# An L of residential road (0,0)->(100,0)->(100,100) and a long detour (0,0)->(0,200)->(100,200)->(100,100).
SHORT_A = Way(1, {"highway": "residential"}, [(0.0, 0.0), (100.0, 0.0)])
SHORT_B = Way(2, {"highway": "residential"}, [(100.0, 0.0), (100.0, 100.0)])
LONG = Way(3, {"highway": "footway"}, [(0.0, 0.0), (0.0, 200.0), (100.0, 200.0), (100.0, 100.0)])
ROADS = [SHORT_A, SHORT_B, LONG]


def test_shortest_route_follows_the_roads_and_is_evenly_sampled():
    (w,) = routes.resolve(region([{"id": "w", "from": [2, 3], "to": [98, 101]}]), Flat(), ROADS, [])
    assert w["length_m"] == pytest.approx(200.0) and w["ways"] == 2  # the L, not the 400 m detour
    p = np.array(w["points_cm"]) / 100
    steps = np.hypot(*np.diff(p[:, :2], axis=0).T)
    assert steps[:-1] == pytest.approx(routes.STEP_M) and steps[-1] <= routes.STEP_M + 1e-6
    # local metres: origin (150, 150); north -> -Y
    assert p[0, :2] == pytest.approx([-150, 150]) and p[-1, :2] == pytest.approx([-50, 50])
    assert p[:, 2] == pytest.approx(10.0 + meshes.LIFT_ROAD_M)


def test_route_rides_bridge_decks():
    from test_bridges import BRIDGE, DTM, NORTH, SOUTH, decks
    from test_bridges import region as bridge_region
    r = bridge_region()
    r = Region(**{**r.__dict__, "walks": [{"id": "w", "from": [1100, 2001], "to": [1100, 2099]}]})
    (w,) = routes.resolve(r, DTM, [SOUTH, BRIDGE, NORTH], decks())
    z = np.array(w["points_cm"])[:, 2] / 100
    assert z.min() == pytest.approx(20.0 + meshes.LIFT_ROAD_M)  # never down into the 15 m river cut


def test_walk_end_far_from_any_road_is_an_error():
    with pytest.raises(ValueError, match="from the road network"):
        routes.resolve(region([{"id": "w", "from": [2, 3], "to": [250, 30]}]), Flat(), ROADS, [])


def test_unconnected_walk_is_an_error():
    island = Way(9, {"highway": "service"}, [(250.0, 250.0), (290.0, 250.0)])
    with pytest.raises(ValueError, match="no road route"):
        routes.resolve(region([{"id": "w", "from": [2, 3], "to": [270, 251]}]), Flat(), ROADS + [island], [])


def test_region_rejects_bad_walks():
    with pytest.raises(ValueError, match="unique"):
        region([{"id": "w", "from": [1, 1], "to": [2, 2]}] * 2).validate()
    with pytest.raises(ValueError, match="outside bbox"):
        region([{"id": "w", "from": [1, 1], "to": [900, 2]}]).validate()


def test_player_start_is_on_the_road_facing_the_target():
    lms = {"a": {"local_m": {"x_east": -140.0, "y_north": -145.0}},   # BNG (10, 5): 5 m off road A
           "b": {"local_m": {"x_east": -50.0, "y_north": -150.0}}}    # BNG (100, 0): due east
    r = region(start_view={"from": "a", "look_at": "b"})
    s = routes.player_start(r, Flat(), ROADS, [], lms)
    assert s["location_cm"] == pytest.approx([-14000.0, 15000.0, (10.0 + meshes.LIFT_ROAD_M) * 100])
    assert s["yaw_deg"] == pytest.approx(0.0, abs=1e-6)  # east is +X


@regions.needs("town-centre")
def test_town_centre_high_street_walk_crosses_the_bridge_on_the_deck():
    m = json.loads((ROOT / "build" / "regions" / "town-centre" / "manifest.json").read_text())
    (w,) = [w for w in m["walks"] if w["id"] == "high-street"]
    p = np.array(w["points_cm"]) / 100
    near = np.hypot(p[:, 0] + 130.4, p[:, 1] - 439.6) < 8  # the River Uck crossing (local; north -> -Y)
    deck = next(b for b in m["bridges"] if 403865125 in b["ways"])
    assert near.any() and p[near, 2].min() > min(deck["deck_ends_m"]) + meshes.LIFT_ROAD_M - 0.01 > 19.8
    assert 900 < w["length_m"] < 1100


def test_a_walk_ending_on_the_region_edge_ends_where_its_road_crosses_it():
    """So the neighbour's walk can start from the very same point (world walks, D20)."""
    diagonal = Way(9, {"highway": "residential"}, [(100.0, 250.0), (130.0, 330.0)])  # crosses n = 300 at e 118.75
    (w,) = routes.resolve(region([{"id": "w", "from": [100, 250], "to": [125, 300]}]), Flat(), [diagonal], [])
    end = np.array(w["points_cm"][-1]) / 100
    assert end[:2] == pytest.approx([118.75 - 150, -(300 - 150)])  # on the edge, not the node 30 m beyond
    assert w["length_m"] == pytest.approx(np.hypot(18.75, 50.0), abs=0.01)
