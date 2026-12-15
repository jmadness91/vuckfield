

def test_no_grass_on_what_is_drawn_and_grass_on_a_band_the_ground_is_only_shaped_for():
    """#159 (D159.2): the bare set is what is drawn over the ground. The streets as drawn: the carriageways (roads_near)
    and the paving drawn (Streets.drawn_near); not a pavement band the ground is shaped for that nothing covers
    (paved_near's #85 no-room and #97 kept strips): grass grows there. And every other thing given (a building, a
    step, a car), None skipped."""
    road = shapely.box(0, 0, 100, 6)
    band = shapely.box(0, 6, 100, 8)  # paved_near: the band the ground is shaped for, along the whole road
    drawn = shapely.box(0, 6, 60, 8)  # drawn_near: its west 60 m; past that, no room for it (#85)
    plan = streets.Streets(carriageway=road, roads_near=road, paved=drawn, paved_near=band, drawn_near=drawn)
    house, step, car = shapely.box(10, 12, 20, 20), shapely.box(14, 8, 16, 12), shapely.box(70, 1, 74.5, 2.8)
    bare = build._grass_bare(plan, [house, None, step, car])
    for g in (road, drawn, house, step, car):
        assert g.difference(bare).area < 1e-9
    assert bare.intersection(shapely.box(60, 6, 100, 8)).area < 1e-9  # the undrawn stretch grows grass
    assert abs(bare.area - shapely.union_all([road, drawn, house, step]).area) < 1e-6  # nothing else (the car is on
    # the road)
