"""Preview built regions in Blender, headless: textured, lit, framed as Unreal frames the same camera (D71).

A fast look before pushing a visual change; the Unreal check stays the gate. Run with the lane's own venv python
from pipeline/ (it starts Blender, whose own Python runs tools/render_glb_blender.py):

  # 1. a region's manifest viewpoints by name ('all': every one), or the world's ("<region>--<viewpoint>")
  python tools/render_glb.py --region nursery-lane --viewpoint highlands-pub --viewpoint nursery-lane --out ../previews/x
  python tools/render_glb.py --world --viewpoint new-town--seam-north --out ../previews/x
  # 2. any camera: BNG E,N and a height, metres over the drawn ground (default 1.7) or absolute ("120aod")
  python tools/render_glb.py --region town-centre --from 547300,121000,1.7 --look 547350,121060 --out ../previews/x
  # 3. an experiment.ps1 spec.json: its level (a region or the world), its viewpoints and cameras
  python tools/render_glb.py --cameras-from ...\\experiments\\before-x\\spec.json --out ../previews/x
  # experiment.ps1-style cameras too: id=x,y,z,pitch,yaw (cm, degrees, in the level's frame: the world level's with
  # --world, the region's with one --region; with several, say which: --camera-level world or --camera-level <region>)
  python tools/render_glb.py --world --camera "eaves=12000,-3400,5200,-5,130" --out ../previews/x
  python tools/render_glb.py --region nursery-lane,harlands --camera-level world --camera "e=1200,-340,520,-5,0" --out x

`previews/` (repo root) is git-ignored. A before/after of your own change: render on main's build to
../previews/before, rebuild with the change, render again with --pair ../previews/before.

Options: --fast (960x540, fewer samples), --size WxH, --samples N, --engine eevee|cycles, --no-trees,
--pair BEFORE_DIR (before/after jpgs in DIR/pairs, as compare_shots.py makes them; a before is BEFORE_DIR/<id>.png or
an experiment's <id>--<i>-<variant>.png, so Unreal's screenshot folders pair too), --labels before,after, --side,
--build DIR (another checkout's build/), --save-blend, --blender PATH (else VUCKFIELD_BLENDER, else Blender 4.5's
default install path). It refuses while an Unreal editor runs (one GPU; --while-unreal overrides, if the unreal lane
agrees).

Each region goes where Unreal puts it: its BNG offset from the world origin (world.json, D2), so a region alone
and the same region in the world render alike. The camera is Unreal's level viewport: 90 degrees across, at any
aspect. A viewpoint is read in its own level's frame (its region's, or the world's with --world). Writes DIR/<id>.png,
DIR/render.json (cameras in BNG and as experiment.ps1 -Camera strings in the cameras' level, timings).
"""
from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLENDER_SCRIPT = Path(__file__).resolve().with_name("render_glb_blender.py")
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe")
WORLD_ORIGIN = (547400.0, 120750.0)  # world.json's origin_bng; read from it when it exists
UNREAL_HFOV_DEG = 90.0  # the editor's level viewport (automation.py shoots through it at 1920 x 1080)
SIZE = (1920, 1080)
FAST_SIZE = (960, 540)
SAMPLES = {"eevee": 32, "cycles": 64}
FAST_SAMPLES = {"eevee": 8, "cycles": 16}
SENSOR_MM = 36.0
EYE_M = 1.7  # viewpoints.py: a camera stands, and looks at, eye height over the ground
CLIP_END_M = 40000.0  # the surround reaches ~15 km from the town
# vuckfield_ue._spawn_environment: the sun's rotator
SUN_PITCH_DEG, SUN_YAW_DEG = -35.0, -140.0
ENVIRONMENT = {
    "sun_strength": 4.0,
    "sun_angle_deg": 0.5357,  # Unreal's DirectionalLight source angle
    "sun_colour": (1.0, 0.97, 0.92),
    "sky_strength": 0.45,
    # the sky's colour by view height (0 the horizon .. 1 straight up), linear RGB, read off Unreal's shots
    "sky_ramp": [[0.0, (0.75, 0.79, 0.80)], [0.17, (0.30, 0.49, 0.64)], [0.5, (0.07, 0.19, 0.42)],
                 [1.0, (0.04, 0.14, 0.36)]],
    "seen_gain": 0.7, "seen_saturation": 1.25,  # the sky the camera sees, against AgX's lift and desaturation
    "below_seen": (0.003, 0.008, 0.02),  # past a region level's edge Unreal shows the atmosphere's dark planet
    "below_light": (0.16, 0.18, 0.12),  # vuckfield_ue.GROUND_BOUNCE: the sky light's lower hemisphere
}
LOOK = {"view_transform": "AgX", "look": "AgX - Medium High Contrast", "exposure": 1.25, "raytracing": True}


class Problem(Exception):
    """A user error: printed without a traceback."""


# --- frames ------------------------------------------------------------------------------------------------------

def to_scene(e: float, n: float, origin) -> tuple[float, float]:
    """BNG metres -> the Blender scene's metres (x east, y north) from `origin` (E, N)."""
    return e - origin[0], n - origin[1]


def unreal_to_bng(location_cm, level_origin) -> tuple[float, float, float]:
    """A point in a level's Unreal frame (cm: x east, y south, z AOD) -> BNG E, N and metres AOD. A region's level
    has its origin_bng at 0; the world level, world.json's origin_bng."""
    x, y, z = location_cm
    return level_origin[0] + x / 100, level_origin[1] - y / 100, z / 100


def bng_to_unreal(e: float, n: float, h: float, level_origin) -> tuple[float, float, float]:
    return (e - level_origin[0]) * 100, (level_origin[1] - n) * 100, h * 100


def unreal_forward(pitch_deg: float, yaw_deg: float) -> tuple[float, float, float]:
    """Unreal's rotator (yaw 0 east, 90 south; pitch up) -> a unit view direction in the scene (x east, y north)."""
    p, y = math.radians(pitch_deg), math.radians(yaw_deg)
    return math.cos(p) * math.cos(y), -math.cos(p) * math.sin(y), math.sin(p)


def unreal_angles(eye, target) -> tuple[float, float]:
    """(pitch, yaw) in Unreal's degrees of a camera at `eye` looking at `target`, both (E, N, AOD)."""
    de, dn, dz = target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]
    yaw = math.degrees(math.atan2(-dn, de)) + 0.0  # + 0.0: no -0.0
    return math.degrees(math.atan2(dz, math.hypot(de, dn))), yaw


def lens_mm(hfov_deg: float, sensor_mm: float = SENSOR_MM) -> float:
    """The focal length that spans `hfov_deg` across a sensor `sensor_mm` wide (Blender, sensor fit horizontal)."""
    return (sensor_mm / 2) / math.tan(math.radians(hfov_deg) / 2)


def vertical_fov(hfov_deg: float, width: int, height: int) -> float:
    """The vertical field of view of an image `width` x `height` spanning `hfov_deg` across (Unreal keeps the
    horizontal angle; so does the camera here)."""
    return math.degrees(2 * math.atan(math.tan(math.radians(hfov_deg) / 2) * height / width))


# --- arguments ---------------------------------------------------------------------------------------------------

def parse_point(text: str, default_h: float = EYE_M) -> tuple[float, float, float, str]:
    """'E,N[,h]' -> (E, N, h, 'ground'): h metres over the drawn ground; 'E,N,<h>aod' -> (E, N, h, 'aod')."""
    parts = [p.strip() for p in text.split(",")]
    if len(parts) not in (2, 3):
        raise Problem(f"{text!r}: want E,N or E,N,height (metres over the ground, or e.g. 120aod)")
    try:
        e, n = float(parts[0]), float(parts[1])
        if len(parts) == 2:
            return e, n, default_h, "ground"
        h = parts[2].lower()
        if h.endswith("aod"):
            return e, n, float(h[:-3]), "aod"
        return e, n, float(h), "ground"
    except ValueError:
        raise Problem(f"{text!r}: want E,N or E,N,height (metres over the ground, or e.g. 120aod)") from None


def parse_camera(text: str) -> dict:
    """experiment.ps1's -Camera: 'id=x,y,z,pitch,yaw' (cm, degrees, in the level's frame)."""
    cid, _, nums = text.partition("=")
    try:
        v = [float(x) for x in nums.split(",")]
    except ValueError:
        v = []
    if not cid or len(v) != 5:
        raise Problem(f"--camera {text!r}: want id=x,y,z,pitch,yaw")
    return {"id": cid, "location_cm": v[:3], "pitch": v[3], "yaw": v[4]}


def parse_size(text: str) -> tuple[int, int]:
    m = re.fullmatch(r"(\d+)x(\d+)", text.strip())
    if not m:
        raise Problem(f"--size {text!r}: want WxH, e.g. 1920x1080")
    return int(m[1]), int(m[2])


def _size_arg(text: str) -> tuple[int, int]:
    try:
        return parse_size(text)
    except Problem as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def read_spec(path) -> dict:
    """An experiment.ps1 spec.json -> {level, viewpoints, cameras}. PowerShell writes it as UTF-8 with a BOM."""
    with open(path, encoding="utf-8-sig") as f:
        spec = json.load(f)
    if "level" not in spec:
        raise Problem(f"{path}: not an experiment spec (no 'level')")
    cams = []
    for c in spec.get("cameras") or []:
        cams.append({"id": c["id"], "location_cm": [float(v) for v in c["location_cm"]],
                     "pitch": float(c["pitch"]), "yaw": float(c["yaw"])})
    return {"level": spec["level"], "viewpoints": [v for v in spec.get("viewpoints") or [] if v], "cameras": cams}


def unreal_running() -> bool:
    """An Unreal editor is running on this PC (a check or an experiment): it has the GPU (one run at a time)."""
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq UnrealEditor.exe", "/NH"], capture_output=True,
                             text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "UnrealEditor.exe" in out


def blender_path(arg: str | None, env=None) -> Path:
    env = os.environ if env is None else env
    p = Path(arg or env.get("VUCKFIELD_BLENDER") or DEFAULT_BLENDER)
    if not p.is_file():
        how = "--blender" if arg else "VUCKFIELD_BLENDER" if env.get("VUCKFIELD_BLENDER") else "the default path"
        raise Problem(f"Blender not found at {p} ({how}). Install Blender 4.5 LTS, or pass --blender "
                      "or set VUCKFIELD_BLENDER to blender.exe")
    return p


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = ap.add_argument_group("what to load")
    what.add_argument("--region", action="append", default=[], help="region id(s), comma-separated or repeated")
    what.add_argument("--world", action="store_true", help="every region in world.json, and the surround if built")
    what.add_argument("--build", type=Path, default=ROOT / "build", help="the build/ to read (default: this checkout's)")
    what.add_argument("--no-trees", action="store_true")
    cams = ap.add_argument_group("cameras")
    cams.add_argument("--viewpoint", action="append", default=[], help="a manifest viewpoint id; 'all' for every one")
    cams.add_argument("--from", dest="frm", action="append", default=[], help="E,N[,h|haod]: a camera (repeatable)")
    cams.add_argument("--look", action="append", default=[], help="E,N[,h|haod]: what the matching --from looks at")
    cams.add_argument("--name", action="append", default=[], help="file names for the --from cameras, in order")
    cams.add_argument("--camera", action="append", default=[], help="id=x,y,z,pitch,yaw (cm, deg; level frame)")
    cams.add_argument("--camera-level", metavar="LEVEL",
                      help="the level whose frame --camera's x,y,z are in: 'world' (L_uckfield) or a loaded region's "
                           "id; needed with --camera and several --region (default: the one region's, or the world's)")
    cams.add_argument("--cameras-from", type=Path, help="an experiment.ps1 spec.json")
    out = ap.add_argument_group("output")
    out.add_argument("--out", type=Path, required=True, help="folder for the PNGs (created)")
    out.add_argument("--fast", action="store_true", help=f"{FAST_SIZE[0]}x{FAST_SIZE[1]}, fewer samples")
    out.add_argument("--size", type=_size_arg, help="WxH (default 1920x1080, Unreal's shots)")
    out.add_argument("--samples", type=int)
    out.add_argument("--engine", choices=("eevee", "cycles"), default="eevee")
    out.add_argument("--hfov", type=float, default=UNREAL_HFOV_DEG, help="degrees across (Unreal's viewport: 90)")
    out.add_argument("--pair", type=Path, help="a folder of before images to pair each render with")
    out.add_argument("--labels", help="before,after labels for --pair")
    out.add_argument("--side", action="store_true", help="pairs side by side (default: stacked, as compare_shots)")
    out.add_argument("--save-blend", action="store_true", help="also save DIR/scene.blend")
    out.add_argument("--blender", help="blender.exe (else VUCKFIELD_BLENDER, else the default install path)")
    out.add_argument("--timeout", type=float, default=60.0, help="minutes before Blender is stopped")
    out.add_argument("--while-unreal", action="store_true",
                     help="render even while an Unreal editor runs (it has the GPU: ask the unreal lane first)")
    return ap


# --- the job -----------------------------------------------------------------------------------------------------

def _load(path: Path) -> dict:
    if not path.is_file():
        raise Problem(f"{path} is missing")
    return json.loads(path.read_text(encoding="utf-8"))


def world_definition(build: Path) -> dict | None:
    """build/world/manifest.json (its regions and offsets), else None."""
    p = build / "world" / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def world_origin() -> tuple[float, float]:
    p = ROOT / "world.json"
    if p.is_file():
        o = json.loads(p.read_text(encoding="utf-8"))["origin_bng"]
        return float(o["e"]), float(o["n"])
    return WORLD_ORIGIN


def region_manifest(build: Path, rid: str) -> dict:
    p = build / "regions" / rid / "manifest.json"
    if not p.is_file():
        raise Problem(f"region {rid!r} is not built in {build}: python -m vuckfield build {rid}")
    return json.loads(p.read_text(encoding="utf-8"))


def region_part(build: Path, rid: str, manifest: dict, origin) -> dict:
    """What Blender imports for a region: every glb its manifest lists (what vuckfield_ue imports), at its offset."""
    o = manifest["coordinates"]["origin_bng"]
    files = [(key, info["file"]) for key, info in manifest["files"].items()
             if isinstance(info, dict) and str(info.get("file", "")).endswith(".glb")]
    for _, f in files:
        if not (build / "regions" / rid / f).is_file():
            raise Problem(f"{rid}: {f} is in its manifest but not in {build / 'regions' / rid}: rebuild it")
    trees = manifest.get("trees")
    return {"id": rid, "dir": str(build / "regions" / rid), "offset_m": [*to_scene(o["e"], o["n"], origin), 0.0],
            "files": [["landmark" if k.startswith("landmark_") else k, f] for k, f in files],
            "trees": {"file": trees["file"], "prototypes": {k: v["file"] for k, v in trees["prototypes"].items()}}
            if trees else None, "built_at": manifest.get("built_at")}


def surround_part(build: Path, region_ids: list[str], origin) -> dict | None:
    """build/world/surround.glb (local metres from the world origin), if it was made for these regions."""
    info_path = build / "world" / "surround.json"
    if not info_path.is_file():
        return None
    info = json.loads(info_path.read_text(encoding="utf-8"))
    o = info.get("origin_bng", {})
    if info.get("regions") != region_ids or (o.get("e"), o.get("n")) != origin:
        print(f"note: {info_path} was made for other regions; not drawn (python -m vuckfield surround)")
        return None
    return {"id": "surround", "dir": str(build / "world"), "offset_m": [0.0, 0.0, 0.0],
            "files": [["surround", info["file"]]], "trees": None}


def plan(a: argparse.Namespace) -> dict:
    """The parts to load and the cameras, all in the scene's frame (world origin, x east, y north)."""
    build = a.build.resolve()
    origin = world_origin()
    regions = [r for item in a.region for r in item.split(",") if r]
    spec = read_spec(a.cameras_from) if a.cameras_from else None
    if spec:
        if regions or a.world:
            raise Problem("--cameras-from names its own level; drop --region / --world")
        if spec["level"] == "world":
            a.world = True
        else:
            regions = [spec["level"]]
    if a.world and regions:
        raise Problem("--world loads every region already; drop --region")
    if not a.world and not regions:
        raise Problem("say what to load: --region <id>[,<id>...], --world, or --cameras-from <spec.json>")
    if spec and a.camera_level and a.camera_level != spec["level"]:
        raise Problem(f"--cameras-from's cameras are in {spec['level']}'s frame (its 'level'); drop --camera-level")
    if a.camera and not a.world and len(regions) > 1 and not a.camera_level:  # two lanes rendered 600 m off (D108.12)
        raise Problem("--camera with several --region: name the level its x,y,z are in, --camera-level world "
                      f"(L_uckfield's frame) or --camera-level <region> (one of {', '.join(regions)})")
    if len(a.frm) != len(a.look):
        raise Problem(f"{len(a.frm)} --from but {len(a.look)} --look: one --look for each --from")
    if a.name and len(a.name) != len(a.frm):
        raise Problem("one --name for each --from")

    wm = world_definition(build) if a.world else None
    if a.world:
        if wm is None:
            raise Problem(f"{build / 'world' / 'manifest.json'} is missing: python -m vuckfield world")
        regions = [r["id"] for r in wm["regions"]]
        o = wm["origin_bng"]
        origin = (float(o["e"]), float(o["n"]))
    manifests = {rid: region_manifest(build, rid) for rid in regions}
    parts = [region_part(build, rid, manifests[rid], origin) for rid in regions]
    if a.world:
        s = surround_part(build, regions, origin)
        if s:
            parts.append(s)
    for rid, m in manifests.items():  # the world joins regions at their offsets; a region alone stands at its own
        if wm:
            off = next(r["offset_cm"] for r in wm["regions"] if r["id"] == rid)
            o = m["coordinates"]["origin_bng"]
            want = [round((o["e"] - origin[0]) * 100, 1), round(-(o["n"] - origin[1]) * 100, 1), 0.0]
            if [round(v, 1) for v in off] != want:
                raise Problem(f"build/world/manifest.json puts {rid} at {off}, its origin at {want}: "
                              "python -m vuckfield world")

    def region_origin(rid):
        o = manifests[rid]["coordinates"]["origin_bng"]
        return float(o["e"]), float(o["n"])

    # the level the cameras' Unreal coordinates are in: --camera-level's, else the world level, else the first
    # region's own level; each viewpoint is in its own level's frame (the world's, or its region's)
    if a.world:
        level, level_origin = "world", origin
        known = {v["id"]: (v, "world", origin) for v in wm.get("viewpoints", [])}
    else:
        level = regions[0]
        level_origin = region_origin(level)
        known = {}
        for rid in reversed(regions):  # the first region that has an id wins
            known.update({v["id"]: (v, rid, region_origin(rid)) for v in manifests[rid].get("viewpoints", [])})
    if a.camera_level == "world":
        level, level_origin = "world", origin
    elif a.camera_level:
        if a.camera_level not in manifests:
            raise Problem(f"--camera-level {a.camera_level!r}: 'world' or a region loaded ({', '.join(regions)})")
        level, level_origin = a.camera_level, region_origin(a.camera_level)

    cams = []

    def from_unreal(cid, location_cm, pitch, yaw, source, frame=None):
        e, n, h = unreal_to_bng(location_cm, level_origin if frame is None else frame)
        x, y = to_scene(e, n, origin)
        cams.append({"id": cid, "location": [x, y, h], "forward": list(unreal_forward(pitch, yaw)),
                     "bng": [round(e, 2), round(n, 2), round(h, 2)], "pitch": pitch, "yaw": yaw, "source": source})

    wanted = list(spec["viewpoints"]) if spec else []
    for v in a.viewpoint:
        wanted += sorted(known) if v == "all" else [v]
    for vid in wanted:
        if vid not in known:
            where = "world" if a.world else ", ".join(regions)
            raise Problem(f"{where} has no viewpoint {vid!r}; it has: {', '.join(sorted(known))}")
        vp, owner, frame = known[vid]
        r = vp["rotation_deg"]
        from_unreal(vid, vp["location_cm"], r["pitch"], r["yaw"], f"viewpoint of {owner}", frame)
    for c in (spec["cameras"] if spec else []) + [parse_camera(t) for t in a.camera]:
        from_unreal(c["id"], c["location_cm"], c["pitch"], c["yaw"], f"camera in {level}'s frame")
    for i, (f, lk) in enumerate(zip(a.frm, a.look)):
        fe, fn, fh, fmode = parse_point(f)
        le, ln, lh, lmode = parse_point(lk)
        cid = a.name[i] if a.name else f"from-{fe:.0f}-{fn:.0f}"
        cams.append({"id": cid, "from": [*to_scene(fe, fn, origin), fh, fmode],
                     "look": [*to_scene(le, ln, origin), lh, lmode], "source": "--from/--look"})
    if not cams:
        raise Problem("no cameras: --viewpoint, --from/--look, --camera or --cameras-from")
    dup = sorted({c["id"] for c in cams if sum(d["id"] == c["id"] for d in cams) > 1})
    if dup:
        raise Problem(f"cameras named twice (one PNG would overwrite the other): {', '.join(dup)}")
    bad = [c["id"] for c in cams if re.search(r'[\\/:*?"<>|]', c["id"])]
    if bad:
        raise Problem(f"camera ids that cannot be file names: {', '.join(bad)}")

    size = a.size or (FAST_SIZE if a.fast else SIZE)
    samples = a.samples or (FAST_SAMPLES if a.fast else SAMPLES)[a.engine]
    sun = unreal_forward(SUN_PITCH_DEG, SUN_YAW_DEG)
    return {
        "origin_bng": list(origin), "level": level, "level_origin_bng": list(level_origin),
        "parts": parts, "cameras": cams,
        "environment": {**ENVIRONMENT, "sun_forward": list(sun)},
        "render": {**LOOK, "engine": a.engine, "width": size[0], "height": size[1], "samples": samples,
                   "sensor_mm": SENSOR_MM, "lens_mm": lens_mm(a.hfov), "hfov_deg": a.hfov,
                   "vfov_deg": vertical_fov(a.hfov, *size), "clip_end_m": CLIP_END_M, "trees": not a.no_trees},
        "out_dir": str(a.out.resolve()),
        "save_blend": str((a.out / "scene.blend").resolve()) if a.save_blend else None,
    }


# --- after the render --------------------------------------------------------------------------------------------

def before_image(before_dir: Path, cid: str) -> Path | None:
    """<id>.png, else an experiment's first <id>--<i>-<variant>.png."""
    p = before_dir / f"{cid}.png"
    if p.is_file():
        return p
    shots = sorted(glob.glob(str(before_dir / f"{glob.escape(cid)}--*.png")),
                   key=lambda s: int(m[1]) if (m := re.search(r"--(\d+)-[^\\/]*\.png$", s)) else 1 << 30)
    return Path(shots[0]) if shots else None


def compare_shots():
    spec = importlib.util.spec_from_file_location("compare_shots", ROOT / "unreal" / "Scripts" / "compare_shots.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_pairs(job: dict, shots: list[dict], before_dir: Path, labels: list[str], side: bool) -> list[str]:
    cs = compare_shots()
    out = []
    for s in shots:
        before = before_image(before_dir, s["id"])
        if before is None:
            print(f"pair: no before for {s['id']} in {before_dir}")
            continue
        path = Path(job["out_dir"]) / "pairs" / f"{s['id']}.jpg"
        cs.pair([str(before), s["file"]], labels, [], None, side, 2400 if side else 1600, str(path))
        out.append(str(path))
        print(f"pair: {path}")
    return out


def experiment_camera(cid: str, eye_scene, forward, origin, level_origin) -> str:
    """'id=x,y,z,pitch,yaw' for experiment.ps1 -Camera in the level's frame."""
    e, n, h = eye_scene[0] + origin[0], eye_scene[1] + origin[1], eye_scene[2]
    x, y, z = bng_to_unreal(e, n, h, level_origin)
    fx, fy, fz = forward
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, fz))))
    yaw = math.degrees(math.atan2(-fy, fx)) + 0.0
    return f"{cid}={x:.0f},{y:.0f},{z:.0f},{pitch:.1f},{yaw:.1f}"


def run(job: dict, blender: Path, timeout_min: float) -> dict:
    out = Path(job["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(job, f)
        job_path = f.name
    cmd = [str(blender), "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(BLENDER_SCRIPT),
           "--", job_path]
    t0 = time.time()
    tail = []
    try:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                              errors="replace") as p:
            for line in p.stdout:
                tail = (tail + [line.rstrip()])[-40:]
                if line.startswith("RENDER_GLB ") or "Error" in line or "Traceback" in line:
                    print(line.rstrip().removeprefix("RENDER_GLB "), flush=True)
                if time.time() - t0 > timeout_min * 60:
                    p.kill()
                    raise Problem(f"Blender ran over {timeout_min} min; stopped")
            code = p.wait()
    finally:
        os.unlink(job_path)
    if code != 0 or not (out / "blender.json").is_file():
        raise Problem(f"Blender failed (exit {code}); its last lines:\n" + "\n".join(tail))
    return json.loads((out / "blender.json").read_text(encoding="utf-8"))


def main(argv=None) -> int:
    a = parser().parse_args(argv)
    try:
        blender = blender_path(a.blender)
        job = plan(a)
        if not a.while_unreal and unreal_running():
            raise Problem("an Unreal editor is running (a check or an experiment) and has the GPU; render when it "
                          "has exited, or pass --while-unreal if the unreal lane agrees")
        for p in job["parts"]:
            if p.get("built_at"):
                print(f"{p['id']}: built {p['built_at']}")
        t0 = time.time()
        result = run(job, blender, a.timeout)
        wall = time.time() - t0
        origin, level_origin = job["origin_bng"], job["level_origin_bng"]
        by_id = {c["id"]: c for c in job["cameras"]}
        for s in result["shots"]:
            e, n, h = s["eye"][0] + origin[0], s["eye"][1] + origin[1], s["eye"][2]
            s["bng"] = [round(e, 2), round(n, 2), round(h, 2)]
            s["experiment_camera"] = experiment_camera(s["id"], s["eye"], s["forward"], origin, level_origin)
            s["source"] = by_id[s["id"]]["source"]
        pairs = []
        if a.pair:
            labels = a.labels.split(",") if a.labels else [a.pair.name or "before", "Blender preview"]
            if len(labels) != 2:
                raise Problem("--labels before,after")
            pairs = make_pairs(job, result["shots"], a.pair, labels, a.side)
        report = {"level": job["level"], "parts": [{k: p.get(k) for k in ("id", "offset_m", "built_at")}
                                                   for p in job["parts"]],
                  "render": job["render"], "blender": result, "wall_s": round(wall, 1), "pairs": pairs}
        (Path(job["out_dir"]) / "render.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        for s in result["shots"]:
            print(f"{s['id']}: {s['file']} ({s['seconds']} s)  -Camera \"{s['experiment_camera']}\" ({job['level']})")
        print(f"{len(result['shots'])} views in {wall:.0f} s (Blender {result['blender']}, scene {result['timings_s']['scene']} s)")
    except Problem as exc:
        print(f"render_glb: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
