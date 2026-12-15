"""#171: main's build against the change's, over each landuse=recreation_ground area of the given regions.
For each ground (5 m inside its outline): terrain vertices, mean COLOR_0 (RGB), mean TEXCOORD_1 (u density, v length),
share of vertices whose colour or grass changed; the terrain's vertices changed farther than 60 m from every ground
(should be none); roads.glb's top area by material inside each ground (2 m out), main -> change; and each path way
crossing a ground untagged for surface: the materials under points 1 m apart along it inside the ground.
    python -I measure171.py <main build/regions> <change build/regions> <region>...
"""
import json
import os
import struct
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("VUCKFIELD_OFFLINE", "1")
sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
import numpy as np  # noqa: E402
import shapely  # noqa: E402
import trimesh  # noqa: E402

from vuckfield import align, build, ground, osm, photos, sources  # noqa: E402
from vuckfield.region import Region  # noqa: E402

PATHS = {"footway", "path", "track", "bridleway", "cycleway"}


def glb_attrs(path):
    data = Path(path).read_bytes()
    jl = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + jl])
    blob = data[20 + jl + 8:]

    def acc(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        dt = {5126: np.float32, 5121: np.uint8, 5123: np.uint16}[a["componentType"]]
        k = {"VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(blob, dt, a["count"] * k, off).reshape(-1, k)
    (p,) = [p for m in doc["meshes"] for p in m["primitives"]]
    att = p["attributes"]
    return acc(att["POSITION"]), acc(att["COLOR_0"]), acc(att["TEXCOORD_1"])


def terrain(d, r):
    pos, col, grass = glb_attrs(d / "terrain.glb")
    e, n = pos[:, 0] + r.origin_e, -pos[:, 2] + r.origin_n
    return e, n, col[:, :3].astype(float), grass.astype(float)


def road_tris(d, r):
    out = []
    f = d / "roads.glb"
    if not f.exists():
        return [], np.zeros((0, 3, 2)), np.array([])
    for m in trimesh.load(f, force="scene", process=False).dump():
        name = m.visual.material.name if getattr(m.visual, "material", None) is not None else ""
        t = m.vertices[m.faces][..., [0, 2]] * [1, -1] + [r.origin_e, r.origin_n]
        a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        area = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2
        keep = area > 1e-6
        out.append((name, t[keep], area[keep]))
    names = np.concatenate([[n] * len(t) for n, t, _ in out]) if out else np.array([])
    return names, np.concatenate([t for _, t, _ in out]), np.concatenate([a for _, _, a in out])


def area_by_material(names, tris, areas, poly):
    c = tris.mean(axis=1)
    inside = shapely.contains_xy(poly, c[:, 0], c[:, 1])
    out = Counter()
    for nm, a in zip(names[inside], areas[inside]):
        out[nm] += a
    return {k: round(v, 1) for k, v in sorted(out.items())}


def materials_at(names, tris, pts):
    polys = shapely.polygons(np.concatenate([tris, tris[:, :1]], axis=1))
    tree = shapely.STRtree(polys)
    pi, ti = tree.query(shapely.points(pts[:, 0], pts[:, 1]), predicate="intersects")
    got = {}
    for p, t in zip(pi, ti):
        got.setdefault(p, set()).add(names[t])
    return Counter("+".join(sorted(got.get(i, {"(none)"}))) for i in range(len(pts)))


def albedo(c0):
    """COLOR_0 (k, 3, 0-255, linear over the grass texture's mean) -> the albedo it draws, sRGB 0-255."""
    lin = ground._lin(photos.GRASS_MEAN) * (c0 / 255.0)
    s = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(np.maximum(lin, 0), 1 / 2.4) - 0.055)
    return s * 255


main_root, change_root = Path(sys.argv[1]), Path(sys.argv[2])
for rid in sys.argv[3:] if __name__ == "__main__" else []:
    r = Region.load(rid)
    osm_path = sources.fetch_osm(r)
    grounds = [(a.id, a.tags.get("name", "?"), shapely.make_valid(a.polygon()))
               for a in osm.read_areas(osm_path, lambda t: t.get("landuse") == "recreation_ground")]
    box = shapely.box(r.min_e, r.min_n, r.max_e, r.max_n)
    grounds = [(i, nm, p) for i, nm, p in grounds if p.intersects(box)]
    field, _ = build.shift_field(r, build.region_alignment(r))  # the paths as the build draws them (#43)
    ways = align.warp_ways([w for w in osm.read_ways(osm_path) if w.tags.get("highway") in PATHS
                            and "surface" not in w.tags], field, densify_if=lambda w: True)
    me, mn, mc, mg = terrain(main_root / rid, r)
    ce, cn, cc, cg = terrain(change_root / rid, r)
    assert np.array_equal(me, ce) and np.array_equal(mn, cn), f"{rid}: terrain vertices differ"
    near = shapely.union_all([p.buffer(60) for _, _, p in grounds]) if grounds else shapely.Polygon()
    far = ~shapely.contains_xy(near, me, mn)
    changed = (np.abs(mc - cc).max(axis=1) > 0) | (np.abs(mg - cg).max(axis=1) > 0)
    print(f"== {rid}: {len(grounds)} grounds; terrain vertices changed {changed.sum()} of {len(me)}, "
          f"farther than 60 m from a ground {int((changed & far).sum())}")
    mnames, mtris, mareas = road_tris(main_root / rid, r)
    cnames, ctris, careas = road_tris(change_root / rid, r)
    whole = shapely.box(r.min_e - 50, r.min_n - 50, r.max_e + 50, r.max_n + 50)
    am, ac = area_by_material(mnames, mtris, mareas, whole), area_by_material(cnames, ctris, careas, whole)
    print(f"  roads.glb m^2, whole region: main {am}\n                         change {ac}")
    print(f"  difference: { {k: round(ac.get(k, 0) - am.get(k, 0), 1) for k in sorted(set(am) | set(ac))} }")
    for gid, name, poly in grounds:
        inner = poly.buffer(-5).intersection(box)
        on = shapely.contains_xy(inner, me, mn)
        if on.sum() == 0:
            print(f"  {gid} {name!r}: no vertex 5 m inside, in the region")
            continue
        print(f"  {gid} {name!r} {poly.intersection(box).area / 1e4:.2f} ha in region, {on.sum()} vertices; changed "
              f"{changed[on].mean():.2f}")
        print(f"    COLOR_0 main {np.round(mc[on].mean(0), 1)} sd {np.round(mc[on].std(0), 1)}  "
              f"change {np.round(cc[on].mean(0), 1)} sd {np.round(cc[on].std(0), 1)}")
        print(f"    albedo (sRGB 0-255, grass mean x tint) main {albedo(mc[on]).mean(0).round(0)} "
              f"change {albedo(cc[on]).mean(0).round(0)}")
        gm, gc = mg[on], cg[on]
        print(f"    grass u main {gm[:, 0].mean():.3f} change {gc[:, 0].mean():.3f}; v main {gm[:, 1].mean():.3f} "
              f"(p10 {np.percentile(gm[:, 1], 10):.2f} p90 {np.percentile(gm[:, 1], 90):.2f}) change "
              f"{gc[:, 1].mean():.3f} (p10 {np.percentile(gc[:, 1], 10):.2f} p90 {np.percentile(gc[:, 1], 90):.2f}); "
              f"bare main {(gm[:, 0] == 0).mean():.3f} change {(gc[:, 0] == 0).mean():.3f}")
        out2 = poly.buffer(2).intersection(box)
        am, ac = area_by_material(mnames, mtris, mareas, out2), area_by_material(cnames, ctris, careas, out2)
        print(f"    roads.glb m^2 main {am}")
        print(f"                  change {ac}")
        for w in ways:
            if len(w.coords) < 2:
                continue
            line = shapely.LineString(w.coords).intersection(poly.intersection(box))
            if line.is_empty or line.length < 1:
                continue
            pts = np.array([line.interpolate(s).coords[0] for s in np.arange(0.5, line.length, 1.0)])
            a, b = materials_at(mnames, mtris, pts), materials_at(cnames, ctris, pts)
            flag = "" if a == b else "   <-- changed"
            print(f"    way {w.id} {w.tags.get('highway')} {line.length:.0f} m: main {dict(a)} change {dict(b)}{flag}")
