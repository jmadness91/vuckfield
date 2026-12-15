"""Checks an imported region against its manifest. Pure Python, no `unreal` import,
so it runs in the editor AND in pipeline/tests (where it is unit-tested).

The importer measures each file's actors' world-space bounds in Unreal and passes them here as
{file_key: {"centre": (x, y, z), "extent": (x, y, z)}} in centimetres. We then work out how
geography (east, north, up in metres) actually landed in Unreal, instead of assuming it.
"""
import itertools
import math
import re

CM_PER_M = 100.0
SCALE_TOLERANCE = 0.02  # +-2% of 100 cm/m
# The pipeline's bounds are exact (rounded to 1 cm), so limits can be tight. Roads sit only
# 15 cm above the terrain: a looser height limit would pass roads buried under it.
MAX_HORIZONTAL_ERROR_CM = 25.0  # per file: bounds centre and size, east/north
MAX_Z_ERROR_CM = 10.0           # per file: bounds centre and size, up
# A street viewpoint's eye is 1.7 m above the drawn terrain; a downward trace must meet ground (terrain,
# or a road 15 cm above it) about that far down. Much less means a roof or a stray collision hull.
MAX_GROUND_ERROR_M = 0.5
# A parked car's middle (#157): the editor's trace finds the drawn ground within this of the pipeline's ground_z_cm
# (the same triangles: a few cm at most). A car in a hedge (1-3 m up) or placed in the wrong frame is far past it.
CAR_GROUND_CM = 10.0
# Unreal may drop a few degenerate triangles on build; any real simplification (Nanite fallback, LODs)
# removes far more. Region 2's terrain went from 650,000 to 1,046 with Nanite on.
MAX_TRIANGLE_LOSS = 0.005
# Unreal gives a mesh's distance field at most ~126 voxels a side here (the editor log says "126x126x126 sparse
# distance field" for every region file), so a mesh wider than this gets voxels coarser than ~0.8 m (5 m for a
# region's terrain, roads or buildings): Lumen and sky occlusion then read a band along every wall and slope as
# solid, and wherever the sun is blocked (a crown's shadow) it rendered near black (#29). Such meshes stay out of
# distance-field lighting.
MAX_DISTANCE_FIELD_SPAN_M = 100.0


def wide_files(manifest):
    """Keys of the region files wider (east or north) than MAX_DISTANCE_FIELD_SPAN_M."""
    out = []
    for key, info in manifest["files"].items():
        b = info["bounds_local_m"]
        if max(b["x_east"][1] - b["x_east"][0], b["y_north"][1] - b["y_north"][0]) > MAX_DISTANCE_FIELD_SPAN_M:
            out.append(key)
    return out


def _axis_maps():
    """All 8 axis-aligned 2D maps (signed permutations), as ((a, b), (c, d)) with
    ue_x = a*east + b*north, ue_y = c*east + d*north."""
    maps = []
    for swap in (False, True):
        for sx, sy in itertools.product((1, -1), (1, -1)):
            maps.append(((0, sx), (sy, 0)) if swap else ((sx, 0), (0, sy)))
    return maps


def _apply(m, e, n):
    return m[0][0] * e + m[0][1] * n, m[1][0] * e + m[1][1] * n


def _det(m):
    return m[0][0] * m[1][1] - m[0][1] * m[1][0]


def _axis_name(m, column):
    """Which UE axis a geographic axis (column 0 = east, 1 = north) points along, e.g. '-Y'."""
    x, y = m[0][column], m[1][column]
    return ("+" if (x or y) > 0 else "-") + ("X" if x else "Y")


def _swap_abs(m, e, n):
    """Half-extents (always positive) under an axis map: a swap moves east's extent to Y."""
    return (abs(m[0][0]) * e + abs(m[0][1]) * n, abs(m[1][0]) * e + abs(m[1][1]) * n)


def fit_horizontal(items):
    """items: [(key, (east_m, north_m) centre, (east_m, north_m) half-size,
                     (x_cm, y_cm) measured centre, (x_cm, y_cm) measured half-size), ...]

    Tries all 8 axis-aligned maps, fits a scale on the centres, and scores each map by its worst
    per-file error over centres AND sizes (sizes disambiguate swapped axes)."""
    results = []
    for m in _axis_maps():
        pred = [_apply(m, *c) for _, c, _, _, _ in items]
        num = sum(px * mc[0] + py * mc[1] for (px, py), (_, _, _, mc, _) in zip(pred, items))
        den = sum(px * px + py * py for px, py in pred)
        s = max(num / den, 0.0) if den else 0.0  # negative scale would just be the opposite map
        per_file = {}
        for (px, py), (key, _, half, mc, mh) in zip(pred, items):
            hx, hy = _swap_abs(m, *half)
            per_file[key] = max(abs(s * px - mc[0]), abs(s * py - mc[1]),
                                abs(s * hx - mh[0]), abs(s * hy - mh[1]))
        results.append((max(per_file.values()), s, m, per_file))
    results.sort(key=lambda r: r[0])
    worst, scale, m, per_file = results[0]
    return {
        "east_is": _axis_name(m, 0),
        "north_is": _axis_name(m, 1),
        "scale_cm_per_m": round(scale, 3),
        "worst_error_cm": round(worst, 1),
        "error_cm_by_file": {k: round(v, 1) for k, v in per_file.items()},
        "next_best_worst_error_cm": round(results[1][0], 1),
        # UE is left-handed (Z up, Y right of X), so a faithful (unmirrored) map has det -1:
        # facing north, east must be on your right.
        "mirrored": _det(m) == 1,
        "matrix": m,
    }


def _centre_m(bounds):
    return {k: (v[0] + v[1]) / 2.0 for k, v in bounds.items()}


def grass_channel(info):
    """The UV channel a file's manifest entry carries the grass in (D159.1: files.terrain.grass, "TEXCOORD_<k>"), or
    None."""
    attribute = (info.get("grass") or {}).get("attribute", "")
    m = re.fullmatch(r"TEXCOORD_(\d+)", attribute)
    return int(m.group(1)) if m else None


def evaluate(manifest, measured, materials=None, ground=None, triangles=None, trees=None, distance_fields=None,
             half_uvs=None, colours_lost=None, water=None, cars=None, queries_alone=None, uv_sets=None):
    """manifest: parsed manifest.json (v2). measured: {file_key: {"centre": xyz_cm, "extent": xyz_cm}}.
    materials (optional): {file_key: {"slots": n, "textured": n, "default": n[, "mismatched": n, "unmapped": n,
    "untiled": n, "problems": [...]]}} from the imported meshes.
    ground (optional): [{"id", "hit": bool, "distance_m", "eye_m"}], a downward trace at each street viewpoint.
    triangles (optional): {file_key: LOD0 triangles in Unreal}; must equal the glb's (no simplification).
    trees (optional): {"expected": n, "trunk": n, "crown_<k>": n} instance counts from the level.
    distance_fields (optional): {file_key: placed actors still affecting distance-field lighting}, for wide files.
    half_uvs (optional): {file_key: meshes storing UVs as float16} (#102: 0 expected; None, unreported, fails).
    colours_lost (optional): {file_key: meshes lacking the vertex colours their glb gives} (0 expected).
    water (optional): {file_key: {"slots", "on_water"}} for each file the manifest gives a flow (D156.2): every slot
      drawn with M_Water (D156.3); a flowing file unreported fails.
    cars (optional, #157): parked.place's counts ({} if the importer has none). Checked wherever the manifest gives
      cars (count > 0): every car of cars.json drawn with all its parts, and the editor's own trace finding the
      ground under each car's middle where the pipeline put it (within CAR_GROUND_CM: not in a hedge, not floating);
      {} (unreported) fails.
    queries_alone (optional, D159.3): {file_key: placed meshes not solid to object queries alone} for each file the
      manifest gives no collision (water): 0 expected; such a file unreported fails.
    uv_sets (optional, D159.3): {file_key: [[UV channels, lightmap UVs built into, lightmap coordinate index]] a
      mesh} for each file the manifest gives a grass channel k (TEXCOORD_k): every mesh at least k + 1 channels of
      its own (the grass among them), its lightmap UVs built into a channel past all of them (Interchange's first
      open one: k + 1 for the terrain), never over the grass; such a file unreported fails. The lightmap coordinate
      index is reported, not asserted: the editor reads 1 on the terrain, the grass channel (pcg-159b2), and nothing
      reads it while the lighting is dynamic (Lumen, a movable sun; D159.3).
    Returns {"verdict": "PASS"|"FAIL", "checks": [...], "fit": {...}}."""
    checks = []

    def check(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    files = manifest["files"]
    missing = [k for k in files if k not in measured]
    check("all files imported and placed", not missing,
          f"missing: {missing}" if missing else f"{len(files)} files")

    items = []
    for key, info in files.items():
        if key in measured:
            b = info["bounds_local_m"]
            c = _centre_m(b)
            half = ((b["x_east"][1] - b["x_east"][0]) / 2, (b["y_north"][1] - b["y_north"][0]) / 2)
            mc, mh = measured[key]["centre"], measured[key]["extent"]
            items.append((key, (c["x_east"], c["y_north"]), half, (mc[0], mc[1]), (mh[0], mh[1])))

    fit = None
    if len(items) >= 3:
        fit = fit_horizontal(items)
        scale_ok = abs(fit["scale_cm_per_m"] / CM_PER_M - 1) <= SCALE_TOLERANCE
        check("scale is metres -> centimetres", scale_ok,
              f"{fit['scale_cm_per_m']} cm per m (expected {CM_PER_M:.0f})")
        check("not mirrored", not fit["mirrored"],
              f"east -> {fit['east_is']}, north -> {fit['north_is']}")
        worst_key = max(fit["error_cm_by_file"], key=fit["error_cm_by_file"].get)
        check("every file in the right place and size", fit["worst_error_cm"] <= MAX_HORIZONTAL_ERROR_CM,
              f"worst {worst_key}: {fit['worst_error_cm']} cm (limit {MAX_HORIZONTAL_ERROR_CM:.0f}); "
              f"next best orientation {fit['next_best_worst_error_cm']} cm")
    else:
        check("orientation measurable", False, f"need >= 3 placed files, got {len(items)}")

    z_errors = {}
    for key, info in files.items():
        if key in measured:
            z = info["bounds_local_m"]["z"]
            centre_err = measured[key]["centre"][2] - (z[0] + z[1]) / 2 * CM_PER_M
            size_err = measured[key]["extent"][2] - (z[1] - z[0]) / 2 * CM_PER_M
            z_errors[key] = round(max(centre_err, size_err, key=abs), 1)
    worst = max(z_errors.items(), key=lambda kv: abs(kv[1]), default=(None, 0.0))
    check("heights match (metres above Ordnance Datum)", abs(worst[1]) <= MAX_Z_ERROR_CM,
          f"worst {worst[0]}: {worst[1]} cm off (limit {MAX_Z_ERROR_CM:.0f})")

    if materials is not None:
        bad = {k: m for k, m in materials.items() if _materials_bad(k, m, files.get(k, {}))}
        total = sum(m["slots"] for m in materials.values())
        check("materials imported (textured, PBR maps used and tiled as in the glb; except flat-colour landmarks "
              "and water)",
              not bad and materials,
              f"problems: {bad}" if bad else f"{total} material slots across {len(materials)} files")

    if triangles is not None:
        bad = {k: f"{n} in Unreal vs {files[k]['triangles']} in glb" for k, n in triangles.items()
               if k in files and abs(n - files[k]["triangles"]) > MAX_TRIANGLE_LOSS * files[k]["triangles"]}
        check("full detail: Unreal draws every triangle the pipeline made", not bad and triangles,
              f"problems: {bad}" if bad else f"{sum(triangles.values())} triangles across {len(triangles)} files")

    if trees is not None:
        crowns = sum(v for k, v in trees.items() if k.startswith("crown_"))
        ok = trees.get("trunk") == trees["expected"] == crowns
        check("every LIDAR tree placed (trunk and crown)", ok,
              f"{trees['expected']} trees: {trees.get('trunk')} trunks, {crowns} crowns")
        if "foliage" in trees:
            n = sum(1 for k in trees if k.startswith("crown_"))
            no_df = trees.get("no_distance_field")  # missing: the importer did not report it, so not verified
            check("tree crowns let light through (two-sided foliage material, no distance-field occlusion)",
                  trees["foliage"] == n and no_df == n,
                  f"{trees['foliage']} of {n} crown prototypes on M_Foliage; {no_df} of {n} without distance-field "
                  f"lighting")

    want_cars = (manifest.get("cars") or {}).get("count") or 0
    if cars is not None and want_cars:
        if not cars:
            check("every parked car drawn on its ground (#157)", False, "cars not reported by the importer")
        else:
            want = cars.get("want") or {}
            drawn = (cars.get("expected") == want_cars and cars.get("placed") == want
                     and all(want.get(k) for k in ("paint", "glass", "tyre")))
            gaps = cars.get("ground_gaps_cm")
            off = None if gaps is None else sum(1 for g in gaps if g is None or abs(g) > CAR_GROUND_CM)
            grounded = gaps is not None and len(gaps) == want_cars and off == 0
            worst = max((abs(g) for g in gaps or () if g is not None), default=None)
            check("every parked car drawn on its ground (#157)", drawn and grounded,
                  f"{cars.get('expected')} of {want_cars} cars ({cars.get('stance')} stance); parts {cars.get('placed')} "
                  f"of {cars.get('want')}; {off} with no ground found or off it by over {CAR_GROUND_CM:.0f} cm "
                  f"(worst {worst} cm)")

    if distance_fields is not None:
        wide = wide_files(manifest)
        bad = {k: distance_fields.get(k, "unreported") for k in wide if distance_fields.get(k) != 0}
        check("wide meshes out of distance-field lighting (no dark smudges by walls, #29)", not bad,
              f"still in it: {bad}" if bad else f"{len(wide)} files wider than {MAX_DISTANCE_FIELD_SPAN_M:.0f} m: "
                                                f"{', '.join(wide)}")

    if half_uvs is not None:
        bad = {k: half_uvs.get(k, "unreported") for k in measured if half_uvs.get(k) != 0}
        if trees is not None and trees.get("half_uvs", 0) != 0:
            bad["trees"] = trees.get("half_uvs")
        check("full-precision UVs on every mesh (float16 shifts tile joints by tens of cm, #102)", not bad,
              f"float16: {bad}" if bad else f"{len(half_uvs)} files")

    if colours_lost is not None:
        bad = {k: colours_lost.get(k, "unreported") for k in measured if colours_lost.get(k) != 0}
        check("vertex colours imported wherever the glb has them (COLOR_0)", not bad,
              f"lost: {bad}" if bad else f"{len(colours_lost)} files")

    if water is not None:
        flowing = [k for k, info in manifest["files"].items() if info.get("flow") and k in measured]
        bad = {k: water.get(k, "unreported") for k in flowing
               if not (isinstance(water.get(k), dict) and water[k]["on_water"] == water[k]["slots"] > 0)}
        check("flowing water drawn with M_Water (COLOR_0 flow)", not bad,
              f"not on it: {bad}" if bad else f"{len(flowing)} files")

    if queries_alone is not None:
        wade = [k for k, info in files.items() if not info.get("collision", True) and k in measured]
        bad = {k: queries_alone.get(k, "unreported") for k in wade if queries_alone.get(k) != 0}
        check("water stops the grass's rays, not the walker (solid to object queries alone, D159.3)", not bad,
              f"not so: {bad}" if bad else f"{len(wade)} files")

    if uv_sets is not None:
        grassy = {k: grass_channel(info) for k, info in files.items() if info.get("grass") and k in measured}
        bad = {}
        for k, ch in grassy.items():
            got = uv_sets.get(k)
            if ch is None or not got or not all(len(m) == 3 and ch < m[0] <= m[1] for m in got):
                bad[k] = got if got else "unreported"
        check("the grass's UV channel kept: lightmap UVs after it (D159.1, D159.3)", not bad,
              f"[channels, lightmap UVs built into, lightmap index] a mesh: {bad}" if bad else
              f"{len(grassy)} files: " + ", ".join(f"{k} grass in {ch}, {sorted({tuple(m) for m in uv_sets[k]})}"
                                                   for k, ch in grassy.items()))

    if ground is not None:
        bad = [g for g in ground if not g["hit"] or abs(g["distance_m"] - g["eye_m"]) > MAX_GROUND_ERROR_M]
        check("walkable ground under every street viewpoint", not bad,
              f"problems: {bad}" if bad else f"{len(ground)} viewpoints, ground at eye height "
                                             f"+-{MAX_GROUND_ERROR_M} m")

    verdict = "PASS" if checks and all(c["ok"] for c in checks) else "FAIL"
    if fit:
        fit = {k: v for k, v in fit.items() if k != "matrix"}
    return {"verdict": verdict, "checks": checks, "fit": fit, "z_error_cm": z_errors}


def _materials_bad(key, m, info=None):
    """Every slot must have a material of ours (not the engine default). Landmarks are flat red and
    files the manifest marks untextured (water) are flat colour; everything else must show one of the
    textures imported with it. A material must use its glb material's normal, metallic-roughness and occlusion
    maps ("unmapped") and tile each as the glb's sampler says ("untiled": a mirrored facade, D70)."""
    if m["slots"] == 0 or m["default"] or m.get("mismatched") or m.get("unmapped") or m.get("untiled"):
        return True
    flat = key.startswith("landmark_") or (info or {}).get("untextured")
    return not flat and m["textured"] < m["slots"]


def summary_line(region_id, result):
    failed = [c["name"] for c in result["checks"] if not c["ok"]]
    tail = "all checks passed" if not failed else "failed: " + "; ".join(failed)
    return f"VUCKFIELD BUILD {region_id}: {result['verdict']} - {tail}"
