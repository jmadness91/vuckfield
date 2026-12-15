"""Region build: sources -> meshes -> glb files + manifest.json."""
from __future__ import annotations

from collections import Counter

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import shapely
import trimesh

from . import aerial, align, bridges, cars, floors, glb, ground, hedges, heightmap, inputs, meshes, osm, outlines, rail, roofs, routes, sources, steps, streets, textures, trees, viewpoints, water, world
from .region import Region, bng_to_lonlat, lonlat_to_bng
from .terrain import Terrain

MANIFEST_VERSION = 2  # v2: per-file bounds_local_m for in-editor verification
SEAM_REACH_M = 40.0  # houses another region draws are matched with this one's this far past its edge (#69), inside
                     # the OSM margin (sources.OSM_MARGIN_M), and inside the LIDAR this region has


def _matches(way: osm.Way, landmark: dict) -> bool:
    key, _, value = landmark["osm"].partition("=")
    return way.tags.get("name") == landmark["name"] and way.tags.get(key) == value


def _landmark_hits(landmark: dict, roads: list[osm.Way], buildings: list[osm.Way], ways: list[osm.Way],
                   taken: frozenset[int] = frozenset()) -> list[osm.Way]:
    """The ways a landmark draws: the roads, or the buildings, with its name and tag. Failing a building, a
    named site whose buildings carry no name (a hospital's or a school's grounds, as OSM often maps them):
    the region's buildings standing on it, except those in `taken` (another landmark's). A landmark whose named
    building exists but belongs to a neighbour (D21) draws nothing here, so the build still says so."""
    if landmark["osm"].startswith("highway="):
        return [w for w in roads if _matches(w, landmark)]
    hits = [w for w in buildings if _matches(w, landmark)]
    if hits or any("building" in w.tags and _matches(w, landmark) for w in ways):
        return hits
    sites = [w.polygon() for w in ways if w.closed and "building" not in w.tags and _matches(w, landmark)]
    sites = [s for s in sites if s.is_valid]
    return [w for w in buildings
            if w.id not in taken and any(s.contains(w.polygon().representative_point()) for s in sites)]


def _export(parts: list[trimesh.Trimesh], path: Path, node_prefix: str) -> dict:
    scene = trimesh.Scene()
    for i, m in enumerate(parts):
        scene.add_geometry(m, node_name=f"{node_prefix}_{i}", geom_name=f"{node_prefix}_{i}")
    # UVs as stored: shifted by whole repeats, piece by piece, near 0 (textures.compact_uv: Unreal's 16-bit UVs);
    # the meshes themselves are left as they were.
    kept = []
    for g in scene.geometry.values():
        uv = getattr(g.visual, "uv", None)
        name = getattr(getattr(g.visual, "material", None), "name", "") or ""
        if uv is not None and len(uv):
            small = textures.compact_uv(name.removeprefix("M_"), uv, g.faces)
            if small is not uv:
                kept.append((g, uv))
                g.visual.uv = small
    try:
        path.write_bytes(glb.name_images(scene.export(file_type="glb", include_normals=True)))
    finally:
        for g, uv in kept:
            g.visual.uv = uv
    return {
        "file": path.name,
        "triangles": int(sum(len(m.faces) for m in parts)),
        "bytes": path.stat().st_size,
        "bounds_local_m": _bounds_local(parts),
    }


def _bounds_local(parts: list[trimesh.Trimesh]) -> dict:
    """AABB in local metres of what is drawn: the vertices a triangle uses. Parts are already glTF y-up: east = x,
    up = y, north = -z. A glb may hold vertices no triangle uses (landmark_forge-close.glb: 28, out to x_east 87.43 m,
    its triangles from 92.05 m); Unreal measures what it draws, and the check failed 2.3 m off (5886c88)."""
    used = [m.vertices[np.unique(np.asarray(m.faces).ravel())] for m in parts if len(m.faces)]
    v = np.vstack(used) if used else np.vstack([m.vertices for m in parts])
    east, up, north = v[:, 0], v[:, 1], -v[:, 2]
    r = lambda a: [round(float(a.min()), 2), round(float(a.max()), 2)]  # noqa: E731
    return {"x_east": r(east), "y_north": r(north), "z": r(up)}


def _buildings_containing(buildings: list[osm.Way], points: list[tuple[float, float]]) -> frozenset[int]:
    """Ids of buildings with at least one of `points` inside (shop POIs -> shopfronts)."""
    if not points or not buildings:
        return frozenset()
    import shapely
    polys = [w.polygon() for w in buildings]
    tree = shapely.STRtree(polys)
    hits = tree.query(shapely.points(np.array(points)), predicate="within")  # (point index, polygon index)
    return frozenset(buildings[i].id for i in set(hits[1].tolist()))


def _roof_material_counts(buildings, surface, fitted, seen, choices, shops, others, seam_houses=()) -> dict:
    """Roof materials and where they came from; and houses touching along a party wall (#63, meshes.mismatched_pairs)
    with two materials, each choosing alone and as drawn. `others`: buildings this region does not draw (D21): a
    house touching one is counted in across_seam. `seam_houses`: the houses among them matched with this region's
    (#69, meshes.seam_neighbours; `fitted`, `seen`, `choices` and `shops` cover them too): the pairs across the seam,
    with both materials as chosen here, are listed in `seam_pairs` for the world's check that the other drew the same."""
    roof_of = lambda w: meshes.building_roof(w, surface, fitted)  # noqa: E731
    alone = {w.id: meshes.roof_choice(w, roof_of(w), seen.get(w.id))[0] for w in buildings}
    before = meshes.mismatched_pairs(buildings, roof_of, alone, shops)
    after = meshes.mismatched_pairs(buildings, roof_of, {w.id: choices[w.id][0] for w in buildings}, shops)
    houses = [w for w in buildings if meshes._house_row_member(w, roof_of(w), shops)]
    tree = shapely.STRtree([shapely.make_valid(w.polygon()) for w in houses]) if houses else None
    across = 0 if tree is None else sum(
        1 for o in others if roofs._is_house(o) and not any(k in o.tags for k in meshes.COMMERCIAL)
        for j in tree.query(o.polygon().buffer(meshes.PAIR_TOUCH_M))
        if houses[int(j)].polygon().distance(o.polygon()) < meshes.PAIR_TOUCH_M)
    mine = [w for w in buildings if meshes._house_row_member(w, roof_of(w), shops)]
    theirs = [w for w in seam_houses if meshes._house_row_member(w, roof_of(w), shops)]
    group = {w.id: k for k, g in enumerate(meshes.roof_pairs(mine + theirs, roof_of, shops)) for w in g}
    seam = sorted([a.id, b.id, choices[a.id][0], choices[b.id][0], a.id in group and group[a.id] == group.get(b.id)]
                  for a in mine for b in theirs if a.polygon().distance(b.polygon()) < meshes.PAIR_TOUCH_M)
    return {
        "seam_pairs": seam,
        "roof_materials": dict(sorted(Counter(choices[w.id][0] for w in buildings).items())),
        "roof_material_sources": dict(sorted(Counter(choices[w.id][1] for w in buildings).items())),
        "roof_pairs": {"touching": after["touching"], "touching_mismatched_alone": before["touching_mismatched"],
                       "touching_mismatched": after["touching_mismatched"], "pairs": after["pairs"],
                       "mismatched_alone": before["mismatched"], "mismatched": after["mismatched"],
                       "across_seam": across, "across_seam_mismatched": sum(p[2] != p[3] for p in seam if p[4])},
    }


def _outline_report(buildings, checks: dict) -> dict:
    mine = [checks[w.id] for w in buildings if w.id in checks]
    return {
        "point_cloud": bool(checks),  # false: no tools/point_classes.py raster for the region, OSM as it is
        "verdicts": dict(sorted(Counter(k.verdict for k in mine).items())),
        "redrawn": [k.as_dict() for k in sorted(mine, key=lambda k: k.way_id) if k.verdict == "redrawn"],
        # wrong by the point cloud but kept: offset (a shift of up to 3 m puts it right: alignment, #43), shared walls
        # (terraces, semis) or a redraw that failed its checks
        "left": [k.as_dict() for k in sorted(mine, key=lambda k: k.way_id)
                 if k.verdict in ("offset", "shared-walls", "rejected")],
    }


_ALIGNMENTS: dict[str, align.Alignment] = {}


def _alignment_key(region: Region) -> str:
    """Hash of everything the shift depends on: the region's sources and the code that estimates it."""
    h = hashlib.sha256(json.dumps([region.min_e, region.min_n, region.max_e, region.max_n]).encode())
    for path in (sources.fetch_osm(region), sources.fetch_dtm(region), sources.fetch_dsm(region),
                 Path(align.__file__), Path(osm.__file__), Path(__file__).parent / "terrain.py"):
        h.update(Path(path).read_bytes())
    return h.hexdigest()


def region_alignment(region: Region, refresh: bool = False, data=None) -> align.Alignment:
    """A region's own OSM -> LIDAR shift (D9). Its neighbours' builds need it too, for the shift field (D22),
    so it is kept per process and on disk (build/regions/<id>/alignment.json, keyed by a hash of its inputs).
    data: (raw ways, dtm, dsm) when the caller has them loaded."""
    if not refresh and region.id in _ALIGNMENTS:
        return _ALIGNMENTS[region.id]
    cache = region.build_dir / "alignment.json"
    key = _alignment_key(region)
    if not refresh and cache.exists():
        stored = json.loads(cache.read_text())
        if stored.get("key") == key:
            _ALIGNMENTS[region.id] = align.Alignment(**stored["alignment"])
            return _ALIGNMENTS[region.id]
    if data is None:
        data = (osm.read_ways(sources.fetch_osm(region)), Terrain.from_geotiff(sources.fetch_dtm(region)),
                Terrain.from_geotiff(sources.fetch_dsm(region)))
    ways, dtm, dsm = data
    a = _ALIGNMENTS[region.id] = align.estimate_offset(osm.buildings(ways, region), dtm, dsm)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"key": key, "alignment": {
        "dx": a.dx, "dy": a.dy, "coverage_before": a.coverage_before, "coverage_after": a.coverage_after,
        "applied": a.applied}}, indent=2))
    return a


def _grass_bare(street_plan: streets.Streets, drawn: list):
    """Where no grass grows (#159, D159.1): what is drawn over the ground. The streets as drawn, the carriageways
    (roads_near) and the paving (drawn_near, D159.2: not paved_near, whose pavement bands with no room or on kept
    strips, #85 and #97, the ground is shaped for but nothing covers), and each of `drawn` (union_all skips None)."""
    return shapely.union_all([street_plan.roads_near, street_plan.drawn_near, *drawn])


def shift_field(region: Region, alignment: align.Alignment) -> tuple[align.ShiftField, dict]:
    """The world's shift field around this region (its own shift, blended to the mean on each seam), and
    the neighbours' shifts for the manifest."""
    nearby = {r.id: (r, region_alignment(r)) for r in world.nearby_regions(region, 2 * align.BLEND_M)}
    field = align.ShiftField([(region, (alignment.dx, alignment.dy))]
                             + [(r, (a.dx, a.dy)) for r, a in nearby.values()])
    return field, {rid: {"dx_east_m": a.dx, "dy_north_m": a.dy} for rid, (_, a) in nearby.items()}


def densified(way) -> bool:
    """Whether a way is densified before the warp (align.warp_ways), so both regions at a seam warp it alike (D22): the
    lines that may cross one (roads, railways, platforms) and the car parks' outlines (#177: each region draws a car
    park to its edge)."""
    return "highway" in way.tags or rail.is_line(way) or rail.is_platform(way) or streets.is_car_park(way)


def build(region_id: str, refresh: bool = False, out_dir: Path | None = None) -> dict:
    started, read = time.time(), inputs.snapshot(region_id)  # what this build reads, for `build changed` (D108.2)
    region = Region.load(region_id)
    out = out_dir or region.build_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / inputs.FILE).unlink(missing_ok=True)  # a build cut short leaves no record that vouches for it (#130)

    terrain = Terrain.from_geotiff(sources.fetch_dtm(region, refresh))
    dsm = Terrain.from_geotiff(sources.fetch_dsm(region, refresh))
    dsm_first = Terrain.from_geotiff(sources.fetch_dsm_first(region, refresh))
    ways = osm.read_ways(sources.fetch_osm(region, refresh))
    owned = {w.id for w in osm.buildings(ways, region)}  # ownership in the shared raw-OSM frame, not shifted
    alignment = region_alignment(region, refresh, data=(ways, terrain, dsm))
    field, nearby = shift_field(region, alignment)
    ways = align.warp_ways(ways, field, densify_if=densified)
    # A road OSM draws beside the floor of the sunken lane it runs in goes onto it (#19 step (a)), on the lines this
    # region and its neighbours keep, so both sides of a seam move it alike.
    floor_lines = floors.stretches(region, world.nearby_regions(region, floors.NEARBY_M))
    ways = floors.snap(ways, floor_lines)
    # Outlines the 2020 point cloud shows are wrong are redrawn from it (D44, #18); every building, owned or not, so
    # pavements stop at the same walls in both regions at a seam. Ownership stays with the raw OSM centroid (D21).
    bbox = (region.min_e, region.min_n, region.max_e, region.max_n)
    outline_checks = outlines.check_all(ways, outlines.load(region.cache_dir, bbox), meshes.road_width)
    ways = outlines.apply(ways, outline_checks)
    roads = osm.roads(ways)
    buildings = [w for w in ways if w.id in owned]  # warped geometry, raw-frame ownership
    raw_shops = np.array(osm.read_shop_points(sources.fetch_osm(region, refresh)), dtype=float).reshape(-1, 2)
    sdx, sdy = field.at(raw_shops[:, 0], raw_shops[:, 1])
    shop_points = list(zip((raw_shops[:, 0] + sdx).tolist(), (raw_shops[:, 1] + sdy).tolist()))
    stops = cars.stops(sources.fetch_osm(region), field)  # crossings and bus stops parked cars keep off (#157)
    shops = _buildings_containing(buildings, shop_points)
    unseen = {wid for wid, k in outline_checks.items() if k.verdict == "not-seen"}  # by the 2020 point cloud (#59)
    # standing in a larger building the point cloud saw, which runs on past them: taken as built since (D59.2)
    replaced = outlines.runs_on(outline_checks)
    shifts = outlines.offset_shifts(outline_checks)  # roofs sampled where offset outlines' buildings stand (#52)
    tops = outlines.load_tops(region.cache_dir, bbox)  # scaffold on a 2020 shell's deck (#59)
    shells: dict[str, int] = {}
    fitted = {w.id: r for w in buildings
              if (r := roofs.fit_roof(w, terrain, dsm, w.id not in unseen, shifts.get(w.id, (0.0, 0.0)), tops,
                                      shells, replaced=w.id in replaced)) is not None}
    # roof colours from the 2009 aerial photo where it reaches (D35), not where it shows the bare ground (#59)
    photo = aerial.load(region.cache_dir, (region.min_e, region.min_n, region.max_e, region.max_n))
    all_outlines = [shapely.make_valid(w.polygon()) for w in ways if "building" in w.tags and w.closed]
    seen = aerial.roofs_seen(photo, {w.id: w.polygon() for w in buildings}, all_outlines)
    # Houses across a seam (#69): the houses another region draws that touch this region's, or a row of them that
    # does, are fitted and read here too, from what that region fits and reads them from (raw-OSM ownership, the shared
    # shift field, every building's outline check, the LIDAR and photo margins), so both regions group the row alike
    # and draw it in one material (D60). Only their roof material is used here.
    reach = shapely.box(region.min_e, region.min_n, region.max_e, region.max_n).buffer(SEAM_REACH_M, join_style="mitre")
    for t in (terrain, dsm):  # an older cache's LIDAR may reach only 10 m past the edge (sources.DTM_MARGIN_M)
        rows, cols = t.h.shape
        reach = reach.intersection(shapely.box(t.west, t.north - rows * t.res, t.west + cols * t.res, t.north))
    seam_houses = meshes.seam_neighbours(buildings, [w for w in ways if "building" in w.tags and w.closed
                                                     and w.id not in owned], reach)
    seam_fitted = {w.id: r for w in seam_houses
                   if (r := roofs.fit_roof(w, terrain, dsm, w.id not in unseen, shifts.get(w.id, (0.0, 0.0)), tops,
                                           replaced=w.id in replaced)) is not None}
    seam_seen = aerial.roofs_seen(photo, {w.id: w.polygon() for w in seam_houses}, all_outlines)
    seam_shops = _buildings_containing(seam_houses, shop_points)
    # The houses of a semi or a terrace share their gable's slopes where the LIDAR lets them (#96), the houses across a
    # seam too: both regions fit the row from the same inputs (#69), so each draws its half to meet the other's.
    # Materials and wall kinds are still chosen on the roofs as fitted alone (D60, D76): sharing moves a house's heights
    # over its own ground, which their grouping reads.
    alone = fitted | seam_fitted
    fitted_alone, shared_stats = fitted, {}
    shared = meshes.shared_roofs(buildings + seam_houses, alone, terrain, dsm, shifts, shops | seam_shops, shared_stats)
    fitted = {k: shared.get(k, r) for k, r in fitted.items()}

    # First, so a heightmap that would run past the LIDAR fails before any glb is overwritten.
    landscape = heightmap.export(region, terrain, out)
    files: dict[str, dict] = {}
    surface = meshes.TerrainSurface(region, terrain)
    survey = surface  # the ground before the streets shape it (a drive's top reaches no higher, #174)
    # one roof material for houses sharing a roof (#63): the halves of a semi, a terrace
    roof_choices = meshes.roof_choices(buildings + seam_houses,
                                       lambda w: meshes.building_roof(w, surface, alone),
                                       seen | seam_seen, shops | seam_shops)
    wall_fits = alone  # and one wall for them (D76), across the seam too
    wall_choices = meshes.wall_choices(buildings + seam_houses, lambda w: meshes.building_roof(w, surface, wall_fits),
                                       shops | seam_shops)
    drawn_roads = [w for w in roads if meshes.road_width(w) is not None]
    beyond = meshes.GroundBeyond(region, surface, terrain)  # past the edge: the grid carried on, not the clamped edge
    # as far past the edge as the street plan reads them, so both regions at a seam shape the ground round a deck
    # alike (#32); a deck wholly past the edge draws nothing here (meshes.road_meshes cuts it on the edge)
    decks = bridges.find_decks(drawn_roads, surface, dsm, meshes.road_width, region, beyond, reach=streets.REACH_M)
    # Streets (#0007, D23): merged carriageways with pavements and paths; road landmarks get their own colour.
    road_landmarks = {lm["id"]: {w.id for w in roads if _matches(w, lm)}
                      for lm in region.landmarks if lm["osm"].startswith("highway=")}
    every_building = [w for w in ways if "building" in w.tags and w.closed]  # owned or not: pavements stop at all
    shop_like = _buildings_containing(every_building, shop_points)  # every building, so neighbours agree (D22)
    frontages = [w for w in every_building if meshes.has_windows(w) and meshes.is_shop(w, shop_like)]
    # The ground's colour (ground batch): land cover from the raw OSM (both sides of a seam read the same) and noise.
    # Read here, before the streets: a path out of the town is unsealed (#127, streets.paved_by).
    ground_cover = ground.for_region(region, sources.fetch_osm(region, refresh), terrain, dsm_first)
    # No pavement band where a kept floor line's floor leaves no room for one (#85), nor on a kept strip where a bank
    # stands on it (#97): this region's and its neighbours', so both sides of a seam drop the same band.
    no_pavement = streets.kept_strips([region, *world.nearby_regions(region, streets.KEPT_NEARBY_M)])
    street_plan = streets.plan(drawn_roads, every_building, decks, region, road_landmarks, frontages=frontages,
                               floor_lines=floor_lines, town=ground_cover.in_town, no_pavement=no_pavement)
    # The world's regions as far as this region's ground reaches past its edge (meshes.REACH_BEYOND_M).
    world_area = shapely.union_all([shapely.box(r.min_e, r.min_n, r.max_e, r.max_n)
                                    for r in [region, *world.nearby_regions(region, meshes.REACH_BEYOND_M)]])
    # Each street's ground is levelled across the road (#19, D66); on that, the ground under and behind pavements is
    # graded down to them (#40, D58), inside the world and keeping roads and paths as they were (#65, D61); the open
    # ground round both follows them (D66), never rising under a building, nor anywhere in a terrain triangle that
    # holds water or a bridge's deck; against a building's wall it may rise, by at most streets.WALL_RISE_M (#73).
    # Everything after stands on it.
    near = shapely.box(region.min_e, region.min_n, region.max_e, region.max_n).buffer(
        streets.REACH_M + 15.0, join_style="mitre")  # as far as levelling and its banks reach past the edge
    house_area = shapely.union_all([shapely.make_valid(w.polygon()) for w in every_building
                                    if w.polygon().intersects(near)])
    water_and_decks = shapely.union_all([water.outline(ways, near)] + [streets.deck_footprint(d) for d in decks])
    no_rise = streets.spared(beyond.grid, water_and_decks) | streets.under(beyond.grid, house_area)
    against_walls = streets.spared(beyond.grid, house_area) & ~no_rise
    level, shaped = streets.shape(beyond.grid, street_plan, world_area, no_rise, against_walls)
    # By a platform the ground goes down to the track's (#64); at a level crossing the road up to the rails (#51).
    # The kerbs below read `level`, as it was before that: a crossing road with pavements would need them raised too
    # (Hempstead Lane, the only one, has none).
    shaped = rail.shape_ground(ways, region, beyond, shaped, dsm, no_rise)
    _, kerb_ground = meshes.regraded(region, beyond, level)  # the pavements' kerb heights: the street levelled
    surface, beyond = meshes.regraded(region, beyond, shaped)
    # Ground past the world's edge under this region's buildings that hang over it (#20); at a seam the neighbour's.
    footprints = {w.id: shapely.make_valid(w.polygon()) for w in buildings}
    apron = meshes.apron_cells(beyond.grid, list(footprints.values()), world_area, limit=beyond.extent())
    files["terrain"] = {}  # written once the front steps and the parked cars are known (below); here, for the order
    pieces, profiles, flats = water.build(region, ways, surface, beyond, seams=world.seams(region))
    water_mesh = water.water_mesh(region, pieces, profiles, flats, surface, water.banks(region, ways, beyond))
    water_near = water.outline(ways, shapely.box(region.min_e, region.min_n, region.max_e, region.max_n).buffer(
        trees.SEARCH_PAST_M, join_style="mitre"))  # trunks keep out of it, a seam's too (#57)
    if water_mesh is not None:
        # Flat-coloured (no base colour map: "untextured") and no collision: the walker wades on the bed, not the
        # surface. Its flow is in COLOR_0 (water.flow_colours, #156): blue is speed / speed_scale_mps; its ripples a
        # normal map (T_water_N) one repeat of which covers normal_tile_m of world (M_Water's TileM, D156.4).
        files["water"] = {**_export([water_mesh], out / "water.glb", "Water"), "untextured": True, "collision": False,
                          "flow": {"attribute": "COLOR_0", "speed_scale_mps": water.SPEED_SCALE_MPS,
                                   "normal_tile_m": textures.WATER_TILE_M}}
    rail_parts, rail_counts, rail_ground = rail.build(ways, region, surface, dsm, beyond)  # track, platforms (#10)
    if rail_parts:
        files["rail"] = _export(rail_parts, out / "rail.glb", "Rail")

    road_parts, landmark_road_parts = streets.street_meshes(street_plan, region, surface, drawn_roads, road_landmarks,
                                                            beyond=beyond, kerb_ground=kerb_ground)
    ground.wear(road_parts, region)  # the tarmac's wear in its vertex colours (#127)
    street_surfaces = shapely.union_all([street_plan.roads_near, street_plan.paved_near])  # not cut at the seam
    # What trunks keep off: the track and platforms, every street surface drawn (carriageways, pavements and paths,
    # #45, not just the carriageway's centreline width) and the water (#57); hedges too, and decks (#158).
    clear = shapely.MultiPolygon(streets._polygons(shapely.union_all(
        [g for g in (rail_ground, street_surfaces, water_near) if g is not None])))
    hedge_parts, hedge_counts, hedge_cover = hedges.build(
        region, ways, drawn_roads, every_building, shapely.union_all([clear, *map(streets.deck_footprint, decks)]),
        surface, world.nearby_regions(region, hedges.WINDOW_M))
    if hedge_parts:  # #158: low vegetation's volumes, collision on (a hedge is a wall to the walker)
        files["hedges"] = {**_export(hedge_parts, out / "hedges.glb", "Hedges"), **hedge_counts,
                           "material": f"M_{hedges.MATERIAL}"}
    door_stats: dict = {}
    doors: dict = {}  # each drawn front door and its flight, which parked cars keep clear of (#157)
    drawn_ground = steps.DrawnGround(beyond, road_parts, (region.origin_e, region.origin_n))

    landmark_info = []
    claimed: set[int] = set()
    named = frozenset(w.id for lm in region.landmarks for w in buildings if _matches(w, lm))  # never a site's too
    for lm in region.landmarks:
        is_road = lm["osm"].startswith("highway=")
        hits = _landmark_hits(lm, roads, buildings, ways, taken=named | claimed)
        if not hits:
            raise RuntimeError(f"landmark {lm['id']!r} not found in OSM data ({lm['osm']}, name={lm['name']!r})")
        claimed.update(w.id for w in hits)
        parts = (landmark_road_parts.get(lm["id"], []) if is_road
                 else meshes.building_meshes(hits, region, beyond, fitted, override="landmark"))
        if not parts:
            raise RuntimeError(f"landmark {lm['id']!r} produced no geometry inside the region bbox")
        key = f"landmark_{lm['id']}"
        files[key] = _export(parts, out / f"{key}.glb", f"Landmark_{lm['id'].replace('-', '_')}")
        e, n = lonlat_to_bng(lm["lon"], lm["lat"])
        ldx, ldy = field.at(e, n)
        e, n = e + float(ldx), n + float(ldy)  # same frame as the warped OSM geometry
        x, y = region.to_local(e, n)
        landmark_info.append({
            "id": lm["id"], "name": lm["name"], "file": f"{key}.glb",
            "osm_way_ids": sorted(w.id for w in hits),
            "local_m": {"x_east": round(x, 2), "y_north": round(y, 2),
                        "z": round(float(terrain.sample(e, n)), 2)},
        })

    files["roads"] = {}  # written once the drives are drawn in it (below); here, so the files keep their order
    files["buildings"] = _export(
        # on `beyond`: the part of a building past the edge stands on the ground drawn there (the apron or the
        # neighbour's terrain), not on the edge repeated (#20)
        meshes.building_meshes([w for w in buildings if w.id not in claimed], region, beyond, fitted, shops=shops,
                               street=street_surfaces, roads=street_plan.roads_near,
                               public=street_plan.public_near, stats=door_stats, seen=seen,
                               choices=roof_choices, walls=wall_choices, drawn=drawn_ground, doors=doors),
        out / "buildings.glb", "Buildings")
    tree_list = trees.detect(region, terrain, dsm, dsm_first, every_building, drawn_roads, surface, clear=clear)
    # where each grows (#158, D158.4): by the water, in a wood, by a street, in a garden or a field. A road's bridge
    # counts as its street: roads_near leaves the decks' spans out (not on the ground), roads.glb draws them tarmac.
    way_by_id = {w.id: w for w in drawn_roads}
    road_decks = [streets.deck_footprint(d) for d in decks if d.bridge_id in way_by_id
                  and way_by_id[d.bridge_id].tags.get("highway") not in meshes.FOOTWAY_CLASSES]
    tree_list = trees.with_contexts(tree_list, ground_cover.cover_at,
                                    shapely.union_all([street_plan.roads_near, *road_decks]), water_near)
    # Parked cars (#157): on drives, at kerbs and in car parks; the first slice's streets and car parks only, off the
    # hedges (D157.2). The households' drives first, which roads.glb draws (private ground: no door, kerb or pavement
    # piece above read it; it reshapes no ground); then the cars, standing on the ground as drawn, the drives and the
    # landmark roads' tarmac too (Nursery Lane is one; the steps' `drawn_ground` reads roads.glb's streets alone).
    car_args = (region, street_plan, street_surfaces, buildings, every_building, doors)
    car_more = (ways, stops, tree_list, cars.FIRST_SLICE.get(region.id))
    drives: list = []
    cars.place(*car_args, steps.DrawnGround(beyond, [], (region.origin_e, region.origin_n)), *car_more, drives=drives,
               hedges=hedge_cover)
    # flush with the paving at its mouth, then a line of its own over ground the streets lowered (#174)
    road_parts.extend(streets.drive_mesh(drives, region, surface, street_plan.paved_near, drawn_ground, survey))
    # The car parks' hard standing (#177): each car park less what else is drawn there or keeps it off, and the banks
    # its outline runs over; flush with its aisles, worn as their tarmac. Here, as the drives: the doors, steps and
    # trees have read the streets (it reshapes no ground), and the cars in its bays stand on it (car_ground).
    parks = streets.car_parks(ways, [street_plan.roads_near, street_plan.drawn_near, house_area, water_and_decks,
                                     rail_ground, *hedge_cover, *drives], region,
                              meshes.TerrainSurface(region, terrain, margin_m=streets.REACH_M), streets.REACH_M)
    parks_m2 = float(parks.intersection(shapely.box(*bbox)).area)
    park_parts = streets.car_park_mesh(parks, region, surface)
    ground.wear(park_parts, region)
    road_parts.extend(park_parts)
    files["roads"] = _export(road_parts, out / "roads.glb", "Roads")
    car_ground = steps.DrawnGround(beyond, road_parts + [p for parts in landmark_road_parts.values() for p in parts],
                                   (region.origin_e, region.origin_n))
    car_list, car_stats = cars.place(*car_args, car_ground, *car_more, hedges=hedge_cover)
    # No grass grows under what is drawn over the ground (#159): streets, buildings and their front steps, water,
    # decks, the railway, the drives and car parks and the parked cars on them
    flights = [f for _, f in doors.values() if f is not None]
    bare = _grass_bare(street_plan, [house_area, water_and_decks, rail_ground, parks, *flights, *drives,
                                     *(c.footprint() for c in car_list)])
    files["terrain"] = {**_export([meshes.terrain_mesh(region, surface, (beyond.grid, apron), ground_cover, bare)],
                                  out / "terrain.glb", "Terrain"),
                        # TEXCOORD_1 (ground.Ground.grass): u the grass's density, v its length, 0 .. 1 each
                        "grass": {"attribute": "TEXCOORD_1", "density": "u", "length": "v"}}

    roof_counts = _roof_material_counts(buildings, surface, alone, seen | seam_seen, roof_choices,
                                        shops | seam_shops, [w for w in every_building if w.id not in owned], seam_houses)
    seam_pairs = roof_counts.pop("seam_pairs")
    alone_of = lambda w: meshes.building_roof(w, surface, fitted_alone)  # noqa: E731
    party_alone, party_drawn = (meshes.wall_steps(buildings, lambda w: meshes.building_roof(w, surface, f), shops,
                                                  alone_of) for f in (fitted_alone, fitted))
    grid = terrain.sample(*np.meshgrid(np.linspace(region.min_e, region.max_e, 50),
                                       np.linspace(region.min_n, region.max_n, 50)))
    olon, olat = bng_to_lonlat(region.origin_e, region.origin_n)
    manifest = {
        "manifest_version": MANIFEST_VERSION,
        "region": region.id,
        "name": region.name,
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "coordinates": {
            "units": "metres",
            "convention": "glTF y-up: +x east, +y up (metres above Ordnance Datum), +z south",
            "origin_bng": {"e": region.origin_e, "n": region.origin_n},
            "origin_wgs84": {"lat": round(olat, 7), "lon": round(olon, 7)},
            "extent_local_m": {
                "x_east": [region.min_e - region.origin_e, region.max_e - region.origin_e],
                "y_north": [region.min_n - region.origin_n, region.max_n - region.origin_n],
            },
            "height_range_m": [round(float(grid.min()), 2), round(float(grid.max()), 2)],
        },
        # Own shift, applied from blend_m inside the edge; towards each nearby region's on a shared seam (D22).
        "osm_alignment": {**alignment.as_dict(), "blend_m": align.BLEND_M, "nearby": nearby},
        # Not in `files`: the importer does not load it; the user imports it as a Landscape by hand.
        "landscape": landscape,
        # Each wall material's texture: the CC0 photographic sets it was made from, or "procedural" (D76).
        "textures": textures.sources(),
        "counts": {
            "road_ways_drawn": sum(1 for w in roads if meshes.road_width(w) is not None
                                   and meshes._clip_lines(w, region)),
            **rail_counts,
            "buildings": len(buildings),
            "buildings_past_world_edge": sum(1 for f in footprints.values() if f.difference(world_area).area > 1e-6),
            "unnamed_buildings": sum(1 for w in buildings if "name" not in w.tags),
            "buildings_from_relations": sum(1 for w in buildings if w.id < 0),
            "shopfronts": door_stats.get("shopfronts", 0),  # buildings drawing one (#148: not every shop can)
            "with_windows": sum(1 for w in buildings if meshes.has_windows(w)),
            "front_doors": door_stats.get("front_doors", 0),  # drawn, not just placed
            # #91: doors moved off a wall with a building straight in front of them, and those with no free wall; #131:
            # those moved to a free bay of the same wall instead
            **{k: door_stats.get(k, 0) for k in ("front_doors_moved", "front_doors_walled", "front_doors_rebayed")},
            # #94: doors whose floor stayed on the terrain's sill, the ground as drawn leaving them no storey
            "doors_on_terrain": door_stats.get("doors_on_terrain", 0),
            # #153: buildings whose storeys were counted over the sill their door would have on the ground alone,
            # under their floor on the paving; and those kept as they were, the recount moving their door
            **{k: door_stats.get(k, 0) for k in ("storeys_recounted", "storeys_recount_refused")},
            # #81: doors whose sill stands over the lowest ground across them by more than steps.STEP_MIN_M; the
            # flights drawn under them, those that could not reach the ground in the room in front, and the doors with
            # no room for even a doorstep (on a party wall, at a carriageway's edge)
            **{k: door_stats.get(k, 0) for k in ("front_doors_over_ground", "front_steps", "front_steps_short",
                                                  "front_steps_none", "front_steps_trimmed", "front_steps_touching")},
            # #127: the pavements and paths drawn by what they are made of (streets.paved_by), and how far their
            # pieces together are from the whole (float noise, under 1e-6 m^2)
            "paved_m2": {k: round(g.area, 1) for k, g in street_plan.paved_by.items()},
            "paved_by_error_m2": float(f"{streets.partition_error(street_plan):.3g}"),
            # #157: the households' drives roads.glb draws (D157.2), inside the region's box; only where there are
            # any, so a region with no parked cars keeps the manifest it had (an Unreal check re-imports on a change)
            **({"drives_m2": round(float(sum(d.intersection(shapely.box(*bbox)).area for d in drives)), 1)}
               if drives else {}),
            # #177: the car parks' hard standing roads.glb draws, inside the region's box; only where there is any (a
            # region with no car park keeps its counts; every manifest's textures gains car_park)
            **({"car_parks_m2": round(parks_m2, 1)} if parks_m2 > 0 else {}),
            "wall_materials": dict(sorted(Counter(wall_choices[w.id] for w in buildings
                                                  if w.id not in claimed).items())),  # D76
            # every touching pair of pitched-roof houses, and those with two walls (whether wall_groups joined them)
            "wall_pairs": meshes.mismatched_pairs(
                buildings, lambda w: meshes.building_roof(w, surface, wall_fits), wall_choices, shops,
                meshes.wall_groups(buildings, lambda w: meshes.building_roof(w, surface, wall_fits), shops)),
            "building_heights_from_lidar": len(fitted),
            # #59: 2020 shells (walls up, no roof) drawn with the default roof: flat and not seen by the point cloud
            # (D54), and flat with scaffold standing on the deck; and whether the point tops were there to tell them.
            # `replaced`: homes standing in a larger building the point cloud saw, taken as built since (D59.2)
            "roof_shells": {**{k: shells.get(k, 0) for k in ("not_seen", "scaffolded", "replaced")},
                            "point_tops": tops is not None},
            "roof_shapes": {shape: sum(1 for w in buildings
                                       if meshes.building_roof(w, surface, fitted).shape == shape)
                            for shape in (*roofs.SHAPES, "complex")},
            # complex roofs (#0008) by their number of wings
            "roof_wings": dict(sorted(Counter(len(r.wings) for r in fitted.values() if r.shape == "complex").items())),
            # gables (counted above) whose ridge is off the middle or whose slopes differ, drawn as two lean-tos (D38)
            "roof_free_ridge_gables": sum(1 for r in fitted.values() if r.shape != "complex" and len(r.wings) == 2),
            # by building, landmarks included (they draw red): what each roof is and where that came from (D35)
            **roof_counts,
            # #96: houses fitted to one shared gable (chains, this region's houses in them, chains refused and why);
            # and over every party wall of houses sharing a roof as fitted alone (meshes.wall_steps), those whose two
            # roofs meet within 1 cm and within 10 cm all along it, fitted alone and as drawn, and those standing
            # further apart as drawn by more than 2 and 5 cm
            "roof_shared": {"groups": shared_stats["groups"], "houses": sum(w.id in shared for w in buildings),
                            **{k: shared_stats.get(k, 0) for k in ("refused", "refused_fit", "refused_rms",
                                                                   "refused_moved", "refused_walls",
                                                                   "refused_creases")},
                            "party_walls": len(party_drawn),
                            **{f"{k}{tag}": sum(v < lim for v in st.values())
                               for k, lim in (("level", 0.01), ("under_10cm", 0.1))
                               for tag, st in (("_alone", party_alone), ("", party_drawn))},
                            **{f"worse_{cm}cm": sum(party_drawn[k] > party_alone[k] + cm / 100 for k in party_drawn)
                               for cm in (2, 5)}},
            "roof_sources": {src: sum(1 for w in buildings
                                      if meshes.building_roof(w, surface, fitted).source == src)
                             for src in ("lidar", "lidar-percentiles", "tags", "default")},
        },
        "landmarks": landmark_info,
        "building_ids": sorted(w.id for w in buildings),  # lets the world check seams on what was drawn
        # houses here touching houses another region draws: [this one, that one, roof materials of both as chosen
        # here, one roof (D60)?] (#69), so the world's check can see the neighbour drew the same
        "roof_seam_pairs": seam_pairs,
        # this region's outlines checked against the 2020 point cloud (D44); the redrawn ones and the bad ones left
        "outlines": _outline_report(buildings, outline_checks),
        # ground drawn past the edge (#20); world.build refuses one that now lies in another region
        "terrain_apron": {"cells": int(apron.sum()), "boxes_bng": meshes.apron_boxes(beyond.grid, apron)},
        "start_view": region.start_view,
        "viewpoints": viewpoints.resolve(region, surface, drawn_roads),
        "player_start": routes.player_start(region, surface, drawn_roads, decks, {lm["id"]: lm for lm in landmark_info}),
        "walks": routes.resolve(region, surface, drawn_roads, decks),
        # Not in `files`: the importer instances these prototypes at every tree instead of placing them.
        "trees": trees.export(tree_list, region, out),
        # Not in `files` either (the importer loads every file there as a glb): rows of cars for its stand-ins (#157)
        "cars": cars.export(car_list, car_stats, region, out),
        "bridges": [d.as_dict() for d in decks if d.footprint().intersects(shapely.box(*bbox))],  # drawn here
        # and the decks past the edge the ground here is shaped round, which the neighbour draws (#32)
        "bridges_past_edge": sorted(d.bridge_id for d in decks if not d.footprint().intersects(shapely.box(*bbox))),
        "files": files,
        "attribution": [
            "Map data (c) OpenStreetMap contributors, ODbL 1.0",
            "Contains Environment Agency information (c) Environment Agency and database right; OGL v3.0",
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    inputs.record(out, read, region_id, time.time() - started)
    return manifest

