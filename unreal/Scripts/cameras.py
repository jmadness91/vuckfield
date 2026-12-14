"""Committed cameras (#103): world-builder/cameras/<issue>-<slug>.json, shot before and after the change by the next
Unreal check, quick or full, on the world level.

    pipeline\\.venv\\Scripts\\python.exe -I unreal\\Scripts\\cameras.py check world-builder\\cameras\\96-dormers.json
        Read the file, place each camera on build/ (heights over the drawn ground), sight-test it on the meshes and
        print what the check would shoot (re-aimed if blocked), as experiment.ps1 -Camera strings. Lanes: run it
        before pushing a camera file.

A file:
    {"issue": 96, "lane": "buildings", "what": "Dormers on the Highlands' rear roof",
     "cameras": [
       {"id": "highlands-rear", "from": "547418.2,119950.4,1.7", "look": "547430.0,119962.5,6.0", "note": "..."},
       {"id": "rocks-road", "from": "546656.2,121650.6,48.5aod", "bearing": 290, "pitch": -12},
       {"id": "snatts-strip", "camera": "-59425,-91101,4394,-9.3,169.1"}]}
Each camera is one of: "camera" (world-level cm and degrees "x,y,z,pitch,yaw", as experiment.ps1 -Camera); "from" +
"look" (BNG "E,N[,h]": h metres over the drawn ground, default 1.7, or "<h>aod"); "from" + "bearing" (compass, 0
north, 90 east) [+ "pitch", degrees, negative down]. World cm: x = (E - origin E) * 100, y = (origin N - N) * 100,
z = AOD m * 100; yaw 0 east, 90 south (world.json's origin).

The sight test (the lesson of 2026-12-09: of ~60 cameras given as coordinates, one stood in a house, four had the eye
in a crown): the eye in a tree crown, under a roof or in a hedge, and the line to the target ("look", or else the first surface on
the view axis) blocked by a mesh or a crown short of it. A blocked camera swings round its target (10-45 degrees
either way) at the same height over the ground, then 1 m higher; it is kept as given if nothing is clear. The drawn
ground is terrain, roads (paving, kerbs) and rail; solid things are buildings, hedges, landmarks and parked cars (the
importer's stand-ins, vuckfield_ue/parked.py's boxes from cars.json, #157); crowns are ellipsoids
from trees.json, each as wide and as tall as its prototype's cards (tree_crown_<k>.glb, scaled as Unreal scales it).
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
REGISTRY = REPO / "world-builder" / "cameras"
EYE_M = 1.7
ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
GROUND = ("terrain", "roads", "rail")
SOLID = ("buildings", "hedges")  # with the landmarks (landmark_*.glb); a region without one skips it
DEFAULT_CROWN = (0.24, 1.0, 1.2)  # (base, top) in tree heights, half-width in crown radii, if a prototype is missing
AXIS_REACH_M = 400.0  # how far the view axis is followed for a target when none is given
SWINGS = (10, -10, 20, -20, 30, -30, 45, -45)

_spec = importlib.util.spec_from_file_location("glbs", HERE / "glbs.py")
glbs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(glbs)
# The cars' shapes as the importer draws them; the file alone, not its package (whose __init__ needs the editor)
_spec = importlib.util.spec_from_file_location("parked", HERE.parent / "Content" / "Python" / "vuckfield_ue" / "parked.py")
parked = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(parked)


class CameraError(ValueError):
    pass


# --- the file ------------------------------------------------------------------------------------------------------

def parse_point(text: str, default_h: float = EYE_M) -> tuple[float, float, float, str]:
    """'E,N[,h]' -> (E, N, h, 'ground'); 'E,N,<h>aod' -> (E, N, h, 'aod') (render_glb.py's --from/--look)."""
    parts = [p.strip() for p in str(text).split(",")]
    try:
        if len(parts) not in (2, 3):
            raise ValueError
        e, n = float(parts[0]), float(parts[1])
        if len(parts) == 2:
            return e, n, default_h, "ground"
        h = parts[2].lower()
        return (e, n, float(h[:-3]), "aod") if h.endswith("aod") else (e, n, float(h), "ground")
    except ValueError:
        raise CameraError(f"{text!r}: want E,N or E,N,height (metres over the ground, or e.g. 54.2aod)") from None


def parse_file(path) -> dict:
    """The file, checked: {"stem", "sha1", "issue", "lane", "what", "cameras": [{"id", "note", one form}]}."""
    path = Path(path)
    raw = path.read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8-sig"))
    except ValueError as exc:
        raise CameraError(f"{path.name}: not JSON ({exc})") from None
    if not isinstance(doc, dict) or not isinstance(doc.get("cameras"), list) or not doc["cameras"]:
        raise CameraError(f"{path.name}: want an object with a non-empty \"cameras\" list")
    unknown = set(doc) - {"issue", "lane", "what", "cameras"}
    if unknown:
        raise CameraError(f"{path.name}: unknown keys {sorted(unknown)}")
    if doc.get("issue") is not None and not isinstance(doc["issue"], int):
        raise CameraError(f"{path.name}: \"issue\" is a number or null")
    cams, seen = [], set()
    for c in doc["cameras"]:
        cid = c.get("id") if isinstance(c, dict) else None
        if not cid or not ID.match(cid) or cid in seen:
            raise CameraError(f"{path.name}: camera id {cid!r}: lower case, digits and hyphens, unique in the file")
        seen.add(cid)
        unknown = set(c) - {"id", "note", "camera", "from", "look", "bearing", "pitch"}
        if unknown:
            raise CameraError(f"{path.name} {cid}: unknown keys {sorted(unknown)}")
        out = {"id": cid, "note": str(c.get("note", ""))}
        if "camera" in c:
            if set(c) & {"from", "look", "bearing", "pitch"}:
                raise CameraError(f"{path.name} {cid}: \"camera\" takes no from/look/bearing/pitch")
            try:
                v = [float(x) for x in str(c["camera"]).split(",")]
            except ValueError:
                v = []
            if len(v) != 5:
                raise CameraError(f"{path.name} {cid}: \"camera\" wants \"x,y,z,pitch,yaw\" (world cm, degrees)")
            out["camera"] = v
        elif "from" in c:
            out["from"] = parse_point(c["from"])
            if ("look" in c) == ("bearing" in c):
                raise CameraError(f"{path.name} {cid}: \"from\" wants one of \"look\" or \"bearing\"")
            if "look" in c:
                if "pitch" in c:
                    raise CameraError(f"{path.name} {cid}: \"look\" sets the pitch; drop \"pitch\"")
                out["look"] = parse_point(c["look"])
            else:
                out["bearing"], out["pitch"] = float(c["bearing"]), float(c.get("pitch", 0.0))
        else:
            raise CameraError(f"{path.name} {cid}: give \"camera\", or \"from\" with \"look\" or \"bearing\"")
        cams.append(out)
    return {"stem": path.stem, "sha1": hashlib.sha1(raw).hexdigest(), "issue": doc.get("issue"),
            "lane": doc.get("lane"), "what": doc.get("what", ""), "cameras": cams}


def registry(root: Path = REGISTRY) -> list[Path]:
    return sorted(Path(root).glob("*.json"))


def origin(repo: Path = REPO) -> tuple[float, float]:
    o = json.loads((repo / "world.json").read_text(encoding="utf-8"))["origin_bng"]
    return float(o["e"]), float(o["n"])


# --- frames --------------------------------------------------------------------------------------------------------

def to_world_cm(p, o) -> list[float]:
    return [round(float(p[0] - o[0]) * 100, 1), round(float(o[1] - p[1]) * 100, 1), round(float(p[2]) * 100, 1)]


def from_world_cm(v, o) -> np.ndarray:
    return np.array([v[0] / 100 + o[0], o[1] - v[1] / 100, v[2] / 100])


def angles(eye, target) -> tuple[float, float]:
    """(pitch, yaw) from eye to target, BNG metres (yaw 0 east, 90 south)."""
    de, dn, dz = target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]
    return math.degrees(math.atan2(dz, math.hypot(de, dn))), math.degrees(math.atan2(-dn, de))


def direction(pitch: float, yaw: float) -> np.ndarray:
    """The unit view vector in BNG (east, north, up) of a world-level pitch and yaw."""
    p, y = math.radians(pitch), math.radians(yaw)
    return np.array([math.cos(p) * math.cos(y), -math.cos(p) * math.sin(y), math.sin(p)])


def bearing_yaw(bearing: float) -> float:
    return (bearing - 90.0 + 180.0) % 360.0 - 180.0


# --- the meshes ----------------------------------------------------------------------------------------------------

def hits(T: np.ndarray, O: np.ndarray, d: np.ndarray) -> np.ndarray:
    """Distances along the ray O + t d (t > 1 mm) at which it meets triangles T (n, 3, 3): Moller-Trumbore."""
    if not len(T):
        return np.zeros(0)
    e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    p = np.cross(d, e2)
    det = (e1 * p).sum(1)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
    s = O - T[:, 0]
    u = (s * p).sum(1) * inv
    q = np.cross(s, e1)
    w = (q * d).sum(1) * inv
    t = (q * e2).sum(1) * inv
    return t[ok & (u >= -1e-9) & (w >= -1e-9) & (u + w <= 1 + 1e-9) & (t > 1e-3)]


class Scene:
    """build/'s regions as triangles in BNG metres (east, north, up), loaded per region on first use, by kind:
    "ground" (terrain, roads, rail), "solid" (buildings, hedges, landmarks, parked cars); and the tree crowns."""

    def __init__(self, build: Path):
        self.regions = []
        for man in sorted(glob.glob(str(Path(build) / "regions" / "*" / "manifest.json"))):
            m = json.loads(Path(man).read_text(encoding="utf-8"))
            c = m["coordinates"]
            o = (c["origin_bng"]["e"], c["origin_bng"]["n"])
            box = [o[0] + v for v in c["extent_local_m"]["x_east"]] + [o[1] + v for v in c["extent_local_m"]["y_north"]]
            self.regions.append({"dir": Path(man).parent, "id": m.get("region"), "origin": o, "box": box,
                                 "trees": (m.get("trees") or {}).get("file"), "cars": m.get("cars"), "parts": None})
        if not self.regions:
            raise CameraError(f"no built regions under {build}: build them first (python -m vuckfield build all)")

    def _load(self, r) -> None:
        parts = []
        files = [(k, r["dir"] / f"{k}.glb") for k in GROUND + SOLID]
        files += [("landmark", Path(p)) for p in sorted(glob.glob(str(r["dir"] / "landmark_*.glb")))]
        for kind, path in files:
            if not path.exists():
                continue
            for mat, T in glbs.triangles(path):
                B = np.empty_like(T)  # glb: x east, y up, z south of the region origin
                B[..., 0], B[..., 1], B[..., 2] = T[..., 0] + r["origin"][0], r["origin"][1] - T[..., 2], T[..., 1]
                parts.append({"kind": "ground" if kind in GROUND else "solid", "glb": f"{r['id']}/{path.stem}",
                              "material": mat, "T": B.astype(np.float64),
                              "lo": B[..., :2].min(1).astype(np.float32), "hi": B[..., :2].max(1).astype(np.float32)})
        cars = r.get("cars") or {}
        if cars.get("count") and (r["dir"] / cars["file"]).exists():
            T = car_triangles(json.loads((r["dir"] / cars["file"]).read_text(encoding="utf-8")), cars["bodies"],
                              r["origin"])
            parts.append({"kind": "solid", "glb": f"{r['id']}/cars", "material": "car", "T": T,
                          "lo": T[..., :2].min(1).astype(np.float32), "hi": T[..., :2].max(1).astype(np.float32)})
        crowns = []
        if r["trees"] and (r["dir"] / r["trees"]).exists():
            t = json.loads((r["dir"] / r["trees"]).read_text(encoding="utf-8"))
            i = {f: t["fields"].index(f) for f in ("x_cm", "y_cm", "ground_z_cm", "height_m", "crown_radius_m",
                                                   "crown_variant")}
            shapes = {}
            for row in t["trees"]:
                k = int(row[i["crown_variant"]])
                if k not in shapes:
                    shapes[k] = crown_shape(r["dir"] / f"tree_crown_{k}.glb")
                base, top, wide = shapes[k]
                h, gz, rad = row[i["height_m"]], row[i["ground_z_cm"]] / 100, row[i["crown_radius_m"]]
                crowns.append((r["origin"][0] + row[i["x_cm"]] / 100, r["origin"][1] - row[i["y_cm"]] / 100,
                               gz + h * (base + top) / 2, wide * rad, h * (top - base) / 2))
        r["parts"], r["crowns"] = parts, np.array(crowns).reshape(-1, 5)

    def window(self, lo, hi, pad: float = 5.0) -> dict:
        """Triangles and crowns whose plan box meets [lo, hi] (E, N) grown by pad: {"parts": [...], "crowns": array}."""
        lo, hi = np.asarray(lo, float) - pad, np.asarray(hi, float) + pad
        parts, crowns = [], []
        for r in self.regions:
            b = r["box"]
            if b[1] + 100 < lo[0] or b[0] - 100 > hi[0] or b[3] + 100 < lo[1] or b[2] - 100 > hi[1]:
                continue  # regions draw past their box (aprons, D57): 100 m
            if r["parts"] is None:
                self._load(r)
            for p in r["parts"]:
                near = (p["hi"][:, 0] >= lo[0]) & (p["lo"][:, 0] <= hi[0]) & (p["hi"][:, 1] >= lo[1]) & (p["lo"][:, 1] <= hi[1])
                if near.any():
                    parts.append({**p, "T": p["T"][near]})
            c = r["crowns"]
            if len(c):
                crowns.append(c[(c[:, 0] + c[:, 3] >= lo[0]) & (c[:, 0] - c[:, 3] <= hi[0])
                                & (c[:, 1] + c[:, 3] >= lo[1]) & (c[:, 1] - c[:, 3] <= hi[1])])
        return {"parts": parts, "crowns": np.vstack(crowns) if crowns else np.zeros((0, 5))}

    def ground(self, e: float, n: float) -> float | None:
        """The highest drawn ground (terrain, roads, rail) under (e, n), metres AOD."""
        w = self.window((e, n), (e, n), pad=0.5)
        z = [500.0 - t.min() for p in w["parts"] if p["kind"] == "ground"
             for t in [hits(p["T"], np.array([e, n, 500.0]), np.array([0.0, 0.0, -1.0]))] if t.size]
        return max(z) if z else None


def car_triangles(doc: dict, bodies: list, origin) -> np.ndarray:
    """Every part of every car in cars.json (doc) as 12 triangles, BNG metres (east, north, up): (n, 3, 3)."""
    T = []
    for row in parked.rows(doc):
        for corners in parked.boxes(row, bodies):
            c = np.array([(origin[0] + x / 100, origin[1] - y / 100, z / 100) for x, y, z in corners])
            T.extend(c[list(face)] for face in parked.BOX_FACES)
    return np.array(T, dtype=np.float64).reshape(-1, 3, 3)


def crown_shape(path: Path) -> tuple[float, float, float]:
    """A crown prototype's (base, top) in tree heights and half-width in crown radii: the importer scales each
    instance by (radius, radius, height) (vuckfield_ue._place_trees)."""
    if not path.exists():
        return DEFAULT_CROWN
    T = np.vstack([t.reshape(-1, 3) for _, t in glbs.triangles(path)])  # x east, y up, z south
    return float(T[:, 1].min()), float(T[:, 1].max()), float(np.hypot(T[:, 0], T[:, 2]).max())


def in_crown(crowns: np.ndarray, p) -> bool:
    """Is p inside a crown? Each is an ellipsoid (E, N, centre z, half-width, half-height): a crown of leaf cards is
    round; the cylinder round it (pick_cameras.py) flagged clear eyes by the trunk and over the top."""
    if not len(crowns):
        return False
    c = crowns
    q = ((c[:, 0] - p[0]) ** 2 + (c[:, 1] - p[1]) ** 2) / c[:, 3] ** 2 + (c[:, 2] - p[2]) ** 2 / c[:, 4] ** 2
    return bool((q < 1.0).any())


def first_hit(w: dict, O, d, reach: float):
    """(t, glb, material) of the first triangle the ray meets within reach, or None."""
    best = None
    for p in w["parts"]:
        t = hits(p["T"], O, d)
        t = t[t <= reach]
        if t.size and (best is None or t.min() < best[0]):
            best = (float(t.min()), p["glb"], p["material"])
    return best


def judge(scene: Scene, eye, target) -> tuple[str | None, str]:
    """(why the camera is blocked or None, what its line meets). eye, target: BNG metres (E, N, AOD)."""
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    w = scene.window(np.minimum(eye[:2], target[:2]), np.maximum(eye[:2], target[:2]))
    if in_crown(w["crowns"], eye):
        return "the eye is in a tree crown", ""
    over = next((p for p in w["parts"] if p["kind"] == "solid" and hits(p["T"], eye, np.array([0.0, 0.0, 1.0])).size),
                None)
    if over is not None:
        why = {"/hedges": "the eye is in a hedge", "/cars": "the eye is in a car"}
        return next((v for k, v in why.items() if over["glb"].endswith(k)), "the eye is under a roof"), ""
    d = target - eye
    dist = float(np.linalg.norm(d))
    d = d / dist
    hit = first_hit(w, eye, d, dist + 1.0)
    meets = f"meets {hit[1]} {hit[2]} at {hit[0]:.1f} m" if hit else f"meets nothing within {dist:.0f} m"
    if hit and hit[0] < dist - 0.5:
        h = eye + hit[0] * d
        if math.hypot(h[0] - target[0], h[1] - target[1]) > 2.5:
            return f"the line {meets}, {dist - hit[0]:.1f} m short of the target", meets
    reach = min(hit[0] if hit else dist, dist)
    crown = next((s for s in np.arange(0.5, reach, 0.25) if in_crown(w["crowns"], eye + s * d)), None)
    if crown is not None:
        return f"a tree crown {crown:.1f} m out on the line ({meets})", meets
    return None, meets


def place(scene: Scene, cam: dict, o) -> dict:
    """A parsed camera -> {"id", "note", "location_cm", "pitch", "yaw", "how", "moved", "target_bng"}."""
    cid = cam["id"]
    if "camera" in cam:
        x, y, z, pitch, yaw = cam["camera"]
        eye = from_world_cm((x, y, z), o)
        target = None
    else:
        e, n, h, kind = cam["from"]
        g = scene.ground(e, n) if kind == "ground" else 0.0
        if g is None:
            raise CameraError(f"{cid}: no drawn ground under E{e} N{n} in build/")
        eye = np.array([e, n, g + h])
        if "look" in cam:
            te, tn, th, tkind = cam["look"]
            tg = scene.ground(te, tn) if tkind == "ground" else 0.0
            if tg is None:
                raise CameraError(f"{cid}: no drawn ground under the target E{te} N{tn} in build/")
            target = np.array([te, tn, tg + th])
            pitch, yaw = angles(eye, target)
        else:
            pitch, yaw = cam["pitch"], bearing_yaw(cam["bearing"])
            target = None
    if target is None:  # the first surface on the view axis is what the camera is for
        d = direction(pitch, yaw)
        far = eye + AXIS_REACH_M * d
        hit = first_hit(scene.window(np.minimum(eye[:2], far[:2]), np.maximum(eye[:2], far[:2])), eye, d, AXIS_REACH_M)
        target = eye + hit[0] * d if hit else None
    out = {"id": cid, "note": cam.get("note", ""), "moved": False, "target_bng": None}
    if target is None:
        why = "the eye is in a tree crown" if in_crown(scene.window(eye[:2], eye[:2])["crowns"], eye) else None
        out.update(location_cm=to_world_cm(eye, o), pitch=round(pitch, 2), yaw=round(yaw, 2),
                   how=f"as given ({'CHECK: ' + why if why else 'clear'}; the axis meets nothing within "
                       f"{AXIS_REACH_M:.0f} m)")
        return out
    out["target_bng"] = [round(float(v), 2) for v in target]
    why, meets = judge(scene, eye, target)
    if why is None:
        out.update(location_cm=to_world_cm(eye, o), pitch=round(pitch, 2), yaw=round(yaw, 2), how=f"as given: {meets}")
        return out
    found = reaim(scene, eye, target)
    if found is None:
        out.update(location_cm=to_world_cm(eye, o), pitch=round(pitch, 2), yaw=round(yaw, 2),
                   how=f"NOT CLEAR anywhere tried, kept as given: {why}")
        return out
    new, swing, extra, meets = found
    p2, y2 = angles(new, target)
    out.update(location_cm=to_world_cm(new, o), pitch=round(p2, 2), yaw=round(y2, 2), moved=True,
               how=f"MOVED ({why}): swung {swing:+d} deg round the target, {extra:.0f} m higher: {meets}")
    return out


def reaim(scene: Scene, eye, target):
    """The first clear camera swung round the target at the same range and height over the ground, then 1 m higher:
    (eye, swing, extra, meets), or None."""
    g0 = scene.ground(eye[0], eye[1])
    if g0 is None:  # over nothing drawn: no height over the ground to keep
        return None
    up = eye[2] - g0
    rng = math.hypot(eye[0] - target[0], eye[1] - target[1])
    b0 = math.atan2(eye[0] - target[0], eye[1] - target[1])
    for extra in (0.0, 1.0):
        for swing in ((0,) if extra else ()) + SWINGS:  # as given, 1 m higher; the swings at both heights
            b = b0 + math.radians(swing)
            e, n = target[0] + rng * math.sin(b), target[1] + rng * math.cos(b)
            g = scene.ground(e, n)
            if g is None:
                continue
            new = np.array([e, n, g + up + extra])
            why, meets = judge(scene, new, target)
            if why is None:
                return new, swing, extra, meets
    return None


def prepare(paths, build: Path, o) -> dict:
    """{stem: {"sha1", "issue", "lane", "what", "cameras": [placed], "error"}} for the given camera files."""
    scene, out = None, {}
    for path in paths:
        try:
            f = parse_file(path)
        except (CameraError, OSError) as exc:
            out[Path(path).stem] = {"error": str(exc), "cameras": []}
            continue
        scene = scene or Scene(build)
        placed, errors = [], []
        for cam in f["cameras"]:
            try:
                placed.append(place(scene, cam, o))
            except CameraError as exc:
                errors.append(str(exc))
        out[f["stem"]] = {k: f[k] for k in ("sha1", "issue", "lane", "what")} | {
            "cameras": placed, "error": "; ".join(errors) or None}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="place and sight-test camera files on build/, print the result")
    c.add_argument("files", nargs="+")
    c.add_argument("--build", default=str(REPO / "build"))
    a = ap.parse_args(argv)
    o = origin()
    bad = 0
    for stem, f in prepare([Path(p) for p in a.files], Path(a.build), o).items():
        print(f"# {stem}: {f.get('what', '')}")
        if f.get("error"):
            print(f"#   ERROR: {f['error']}")
            bad += 1
        for cam in f["cameras"]:
            x, y, z = cam["location_cm"]
            print(f"#   {cam['id']}: {cam['how']}")
            print(f"{cam['id']}={x:.0f},{y:.0f},{z:.0f},{cam['pitch']:.1f},{cam['yaw']:.1f}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
