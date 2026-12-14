"""Cameras with a clear line of sight, for experiment.ps1 -Camera on the world level.

  python -I unreal/Scripts/pick_cameras.py <name>=<what>[@<bearing>] [...]

<what> is one of:
  way:<id>[+<id>]   a building's roof (or a semi's, both halves): cameras up in the air, about 30 degrees down,
                    from the corners (diagonals of the footprint's long axis), the first two clear ones at least 90
                    degrees apart; @<bearing> (compass, 0 north, 90 east: where the camera stands, seen from the
                    building) asks for one camera as near that side as is clear instead. The footprint comes from
                    the cached map.osm files, moved by its region's OSM alignment (manifest `osm_alignment`) as
                    the build moves it; a redrawn outline (D44) is not followed.
  bng:<E>,<N>       a spot on the ground: an 'along' camera low (2.5-6 m) on the local roads' axis and a
                    'side' camera across it, higher (session 5's road picker).
A camera is clear when its sight line to the target (and, for a roof, to most of the footprint's corners) stays 0.7 m
over the terrain, roads, rails, landmarks, building tops and parked cars (a 1 m grid of the max height per cell, from every region
in build/; the target building's own cells are left out) and outside every tree crown (a cylinder of crown radius
+ 1 m from a tenth of the tree's height, below a conifer's crown base, to its top + 0.5 m; trunks are not tested).
Street-level cameras placed by hand missed twice (a gable wall, a shop in front); side cameras at crown height landed
inside trees twice: hence this.

Prints one "id=x,y,z,pitch,yaw" per camera, and a comment line saying where each came from. World cm:
x = (E - 547400) * 100, y = (120750 - N) * 100, z = AOD m * 100; yaw 0 east, 90 south.
Reads build/ outputs and the OSM cache (downloaded data): run it with `python -I`.
"""
import argparse
import glob
import json
import math
import os
import sys
import xml.etree.ElementTree as ET

import importlib.util

import numpy as np
import trimesh

# The cars' shapes as the importer draws them (#157); the file alone, not its package (whose __init__ needs the editor)
_spec = importlib.util.spec_from_file_location("parked", os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Content", "Python", "vuckfield_ue", "parked.py"))
parked = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(parked)

W = 90.0  # half window round a target, m
CLEAR_M = 0.7
CROWN_FROM = 0.1  # of a tree's height: under pipeline trees.py's CONIFER_BASE (0.12) and CROWN_BASE (0.24)
# roads.glb's walkable tops a bng: spot is aimed along: the carriageway, and streets' paved surfaces (#127 step 2 splits
# the paving into footway asphalt, flags and unsealed paths; the kerb is their skirt, the markings paint on tarmac)
GROUND_MATERIALS = ("M_tarmac", "M_paving", "M_footway", "M_path")


def regions(repo):
    out = []
    for man in sorted(glob.glob(os.path.join(repo, "build", "regions", "*", "manifest.json"))):
        with open(man, encoding="utf-8") as f:
            o = json.load(f)["coordinates"]["origin_bng"]
        out.append((os.path.dirname(man), o["e"], o["n"]))
    if not out:
        sys.exit(f"no build/regions/*/manifest.json under {repo}: build the regions first")
    return out


_scenes = {}


def geoms(d, name):
    key = (d, name)
    if key not in _scenes:
        p = os.path.join(d, name + ".glb")
        _scenes[key] = trimesh.load(p, force="scene").dump() if os.path.exists(p) else []
    return _scenes[key]


def cars_tops(d, oe, on):
    """Each parked car of the region in d (its manifest's `cars`, cars.json) as its plan box and top: [(e_lo, n_lo,
    e_hi, n_hi, top AOD m)], from the stand-ins' parts (vuckfield_ue/parked.py)."""
    man = os.path.join(d, "manifest.json")
    if not os.path.exists(man):  # a folder of glbs alone (the tests')
        return []
    with open(man, encoding="utf-8") as f:
        cars = json.load(f).get("cars") or {}
    path = os.path.join(d, cars.get("file", "cars.json"))
    if not cars.get("count") or not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    out = []
    for row in parked.rows(doc):
        c = np.array([corner for box in parked.boxes(row, cars["bodies"]) for corner in box])
        e, n = oe + c[:, 0] / 100, on - c[:, 1] / 100
        out.append((e.min(), n.min(), e.max(), n.max(), c[:, 2].max() / 100))
    return out


class Window:
    """Max height per 1 m cell (terrain, roads, rails, buildings, hedges, landmarks, parked cars), the terrain alone, and
    the tree crowns round (e0, n0)."""

    def __init__(self, regs, e0, n0):
        self.e0, self.n0 = e0, n0
        size = int(2 * W)
        self.top = np.full((size, size), -1e9)
        self.ground = np.full((size, size), -1e9)
        self.crowns = []
        for d, oe, on in regs:
            names = ["terrain", "roads", "rail", "buildings", "hedges"] + sorted(
                os.path.basename(f)[:-4] for f in glob.glob(os.path.join(d, "landmark_*.glb")))
            for name in names:
                for g in geoms(d, name):
                    t = g.triangles
                    es, ns = t[:, :, 0] + oe, on - t[:, :, 2]
                    near = (es.max(1) > e0 - W) & (es.min(1) < e0 + W) & (ns.max(1) > n0 - W) & (ns.min(1) < n0 + W)
                    for i in np.nonzero(near)[0]:
                        c0, c1 = max(0, int(es[i].min() - (e0 - W))), min(size - 1, int(es[i].max() - (e0 - W)))
                        r0, r1 = max(0, int(ns[i].min() - (n0 - W))), min(size - 1, int(ns[i].max() - (n0 - W)))
                        h = t[i, :, 1].max()
                        grids = (self.top, self.ground) if name == "terrain" else (self.top,)
                        for grid in grids:
                            grid[r0:r1 + 1, c0:c1 + 1] = np.maximum(grid[r0:r1 + 1, c0:c1 + 1], h)
            for e_lo, n_lo, e_hi, n_hi, top in cars_tops(d, oe, on):
                if e_hi > e0 - W and e_lo < e0 + W and n_hi > n0 - W and n_lo < n0 + W:
                    c0, c1 = max(0, int(e_lo - (e0 - W))), min(size - 1, int(e_hi - (e0 - W)))
                    r0, r1 = max(0, int(n_lo - (n0 - W))), min(size - 1, int(n_hi - (n0 - W)))
                    self.top[r0:r1 + 1, c0:c1 + 1] = np.maximum(self.top[r0:r1 + 1, c0:c1 + 1], top)
            tp = os.path.join(d, "trees.json")
            if os.path.exists(tp):
                with open(tp, encoding="utf-8") as f:
                    trees = json.load(f)["trees"]
                for x, y, gz, h, r, *_ in trees:
                    e, n = oe + x / 100, on - y / 100
                    if abs(e - e0) < W + 10 and abs(n - n0) < W + 10:
                        self.crowns.append((e, n, gz / 100 + CROWN_FROM * h, gz / 100 + h + 0.5, r + 1.0))
        self.skip = np.zeros((size, size), bool)  # cells left out of the test (the target building)

    def cell(self, grid, e, n):
        c, r = int(e - (self.e0 - W)), int(n - (self.n0 - W))
        if 0 <= r < grid.shape[0] and 0 <= c < grid.shape[1]:
            return grid[r, c]
        return None

    def clear(self, cam, target, stop_short=3.0):
        (ce, cn, cz), (te, tn, tz) = cam, target
        length = math.dist(cam, target)
        for s in np.arange(0.0, max(0.0, length - stop_short), 0.5):
            f = s / length
            e, n, z = ce + f * (te - ce), cn + f * (tn - cn), cz + f * (tz - cz)
            h = self.cell(self.top, e, n)
            if h is None:
                return False
            if not self.cell(self.skip, e, n) and z < h + CLEAR_M:
                return False
            for xe, xn, z0, z1, r in self.crowns:
                if z0 <= z <= z1 and math.hypot(e - xe, n - xn) < r:
                    return False
        return True


def camera(cid, cam, target):
    (ce, cn, cz), (te, tn, tz) = cam, target
    dx, dy = te - ce, -(tn - cn)
    yaw = math.degrees(math.atan2(dy, dx))
    pitch = math.degrees(math.atan2(tz - cz, math.hypot(dx, dy)))
    return f"{cid}={(ce - 547400) * 100:.0f},{(120750 - cn) * 100:.0f},{cz * 100:.0f},{pitch:.1f},{yaw:.1f}"


def footprint(cache, way_ids):
    """The ways' outline in BNG metres (one ring round them all), the first one's tags, and the region whose cached
    map.osm had it."""
    import shapely
    from pyproj import Transformer
    to_bng = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)
    polys, tags, region = {}, None, None
    for path in sorted(glob.glob(os.path.join(cache, "*", "map.osm"))):
        root = ET.parse(path).getroot()
        nodes = None
        for w in root.iter("way"):
            wid = int(w.get("id"))
            if wid not in way_ids or wid in polys:
                continue
            if nodes is None:
                nodes = {n.get("id"): (float(n.get("lon")), float(n.get("lat"))) for n in root.iter("node")}
            pts = [nodes[nd.get("ref")] for nd in w.iter("nd") if nd.get("ref") in nodes]
            polys[wid] = shapely.Polygon([to_bng.transform(lon, lat) for lon, lat in pts])
            if wid == way_ids[0]:
                tags = {t.get("k"): t.get("v") for t in w.iter("tag")}
                region = os.path.basename(os.path.dirname(path))
        if len(polys) == len(way_ids):
            break
    missing = [w for w in way_ids if w not in polys]
    if missing:
        sys.exit(f"way(s) {missing} in no cached map.osm under {cache}")
    shape = shapely.union_all(list(polys.values()))
    if shape.geom_type != "Polygon":
        shape = shape.convex_hull
    return np.array(shape.exterior.coords), tags, region


def alignment(repo, region):
    """The shift (E, N metres) the build applied to that region's OSM data, or none. Near a seam it is only about
    right (to ~0.5 m): the build blends neighbours' shifts within 50 m of it, and a building there may be found in
    the neighbour's map.osm first (downloads reach 50 m past their edge)."""
    man = os.path.join(repo, "build", "regions", region, "manifest.json")
    if not os.path.exists(man):
        return 0.0, 0.0
    with open(man, encoding="utf-8") as f:
        a = json.load(f).get("osm_alignment") or {}
    return (a.get("dx_east_m", 0.0), a.get("dy_north_m", 0.0)) if a.get("applied") else (0.0, 0.0)


def roof_cams(regs, repo, cache, cid, way_ids, bearing):
    ring, tags, region = footprint(cache, way_ids)
    ring = ring + alignment(repo, region)
    ce0, cn0 = ring[:-1].mean(axis=0)
    win = Window(regs, ce0, cn0)
    import shapely
    poly = shapely.Polygon(ring).buffer(1.5)  # the building's own cells, and its eaves
    size = win.top.shape[0]
    cols, rows = np.meshgrid(np.arange(size), np.arange(size))
    inside = shapely.contains_xy(poly, (cols + 0.5) + win.e0 - W, (rows + 0.5) + win.n0 - W)
    win.skip = inside
    tops = np.where(inside, win.top, -1e9)
    ridge = float(tops.max())
    ground = float(np.where(inside & (win.ground > -1e8), win.ground, 1e9).min())
    if ground > 1e8:
        ground = ridge - 6.0
    # the long axis of the outline, and its reach from the centre
    p = ring[:-1] - (ce0, cn0)
    axis = np.linalg.eigh(p.T @ p)[1][:, -1]
    axis_bearing = math.degrees(math.atan2(axis[0], axis[1]))
    reach = float(np.hypot(*p.T).max())
    aim = (ce0, cn0, (ridge + ground) / 2 + 0.25 * (ridge - ground))
    corners = [(e, n, ground + 0.75 * (ridge - ground)) for e, n in ring[:-1]]
    if bearing is None:
        bearings = [axis_bearing + a for a in (45, 135, 225, 315)]
        spread = (0, 15, -15, 30, -30)
    else:
        bearings = [bearing]
        spread = (0, 10, -10, 20, -20, 30, -30, 45, -45, 60, -60)
    found = []
    for b0 in bearings:
        best = None
        for dist in (reach + 14, reach + 20, reach + 28):
            for down in (30, 24, 36, 18, 42):
                for s in spread:
                    b = math.radians(b0 + s)
                    ce, cn = ce0 + dist * math.sin(b), cn0 + dist * math.cos(b)
                    cz = aim[2] + dist * math.tan(math.radians(down))
                    cam = (ce, cn, cz)
                    if not win.clear(cam, aim, stop_short=0.0):
                        continue
                    seen = sum(win.clear(cam, c, stop_short=0.0) for c in corners)
                    if seen < 0.75 * len(corners):
                        continue
                    best = (cam, dist, down, (b0 + s) % 360, seen)
                    break
                if best:
                    break
            if best:
                break
        if best:
            found.append(best)
    if bearing is None:  # two clear corners at least 90 degrees apart, the first ones found
        pick = found[:1]
        for f in found[1:]:
            if abs((f[3] - pick[0][3] + 180) % 360 - 180) >= 90:
                pick.append(f)
                break
        found = pick
    name = tags.get("name") or " ".join(x for x in (tags.get("addr:housenumber"), tags.get("addr:street")) if x)
    out = []
    for i, (cam, dist, down, b, seen) in enumerate(found):
        sid = cid if bearing is not None or len(found) == 1 else f"{cid}-{compass(b)}"
        what = f"way {'+'.join(map(str, way_ids))} {name or tags.get('building', '')} (E{ce0:.0f} N{cn0:.0f})"
        print(f"# {sid}: {what}: ridge {ridge:.1f}, ground {ground:.1f} m AOD; "
              f"camera {dist:.0f} m out on bearing {b:.0f}, {down} deg down; {seen}/{len(corners)} corners in sight")
        out.append(camera(sid, cam, aim))
    if not found:
        print(f"# {cid}: way {'+'.join(map(str, way_ids))}: NO CLEAR VIEW")
    return out


def compass(b):
    return ("n", "ne", "e", "se", "s", "sw", "w", "nw")[int(((b % 360) + 22.5) // 45) % 8]


def spot_cams(regs, cid, e, n):
    win = Window(regs, e, n)
    tz = win.cell(win.ground, e, n)
    pts = []
    for d, oe, on in regs:
        for g in geoms(d, "roads"):
            if getattr(getattr(g.visual, "material", None), "name", "") not in GROUND_MATERIALS:
                continue
            c = g.triangles_center
            ce, cn = c[:, 0] + oe, on - c[:, 2]
            sel = np.hypot(ce - e, cn - n) < 10
            pts += list(zip(ce[sel], cn[sel]))
    if not pts:
        print(f"# {cid}: no road, footway, paving or path within 10 m of E{e} N{n}")
        return []
    p = np.array(pts) - np.mean(pts, axis=0)
    de, dn = np.linalg.eigh(p.T @ p)[1][:, -1]
    found = {}
    for kind, dists, heights, angles in (
            ("along", (16, 12, 22, 9), (2.5, 4, 6), (0, 180, 15, -15, 195, 165)),
            ("side", (18, 24, 30), (8, 12, 16, 22), (90, -90, 60, -60, 120, -120, 30, -30, 150, -150))):
        for dist in dists:
            for h in heights:
                for a in angles:
                    ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
                    ue, un = -(de * ca - dn * sa), -(de * sa + dn * ca)  # from the spot out to the camera
                    ce, cn = e + dist * ue, n + dist * un
                    g = win.cell(win.ground, ce, cn)
                    if g is None or g < -1e8:
                        continue
                    if win.clear((ce, cn, g + h), (e, n, tz + 0.3)):
                        found[kind] = (camera(f"{cid}-{kind}", (ce, cn, g + h), (e, n, tz)), dist, h, a)
                        break
                if kind in found:
                    break
            if kind in found:
                break
    print(f"# {cid}: E{e} N{n} ground {tz:.2f}, axis E{de:+.2f} N{dn:+.2f}; "
          + "; ".join(f"{k}: {v[1]} m out, {v[2]} m up, {v[3]} deg" for k, v in found.items())
          + ("" if len(found) == 2
             else "  (NO CLEAR " + ", ".join(k for k in ("along", "side") if k not in found) + ")"))
    return [v[0] for v in found.values()]


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("targets", nargs="+", help="<name>=way:<id>[+<id>][@<bearing>] or <name>=bng:<E>,<N>")
    ap.add_argument("--repo", default=os.path.normpath(os.path.join(here, "..", "..")))
    ap.add_argument("--osm-cache", help="the data/cache holding <region>/map.osm (default: <repo>/data/cache)")
    a = ap.parse_args()
    regs = regions(a.repo)
    cache = a.osm_cache or os.path.join(a.repo, "data", "cache")
    out = []
    for t in a.targets:
        cid, _, what = t.partition("=")
        kind, _, rest = what.partition(":")
        if kind == "way":
            way, _, b = rest.partition("@")
            out += roof_cams(regs, a.repo, cache, cid, [int(w) for w in way.split("+")], float(b) if b else None)
        elif kind == "bng":
            e, n = (float(v) for v in rest.split(","))
            out += spot_cams(regs, cid, e, n)
        else:
            sys.exit(f"{t!r}: want <name>=way:<id>[@<bearing>] or <name>=bng:<E>,<N>")
    print(", ".join(f'"{c}"' for c in out))


if __name__ == "__main__":
    main()
