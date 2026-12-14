"""Where the player is, in the town's own terms, for the testing tools (#168, D168.1): the overlay's numbers, the
fast-travel list and its landing search, the console commands' parsing and the view copied as a camera-file entry.
Pure Python (no `unreal`, no numpy: UE's Python has none), unit-tested in pipeline/tests/test_ue_devtools.py; the
editor side is devtools.py.

The level frame (D2, pipeline world.py offset_cm, unreal/Scripts/cameras.py): x = (E - origin E) * 100,
y = (origin N - N) * 100, z = metres above Ordnance Datum * 100; yaw 0 east, 90 south, -90 north. The world level's
origin is world.json's; a region level's is its region's own.
"""
import json
import math
import re

COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
GRID_LETTERS = "ABCDEFGHJKLMNOPQRSTUVWXYZ"  # the National Grid's alphabet: no I
GRID_E_MAX, GRID_N_MAX = 700000, 1300000    # the 100 km squares from SV (0, 0) to HP


class PlaceError(ValueError):
    pass


# --- the level frame and the National Grid --------------------------------------------------------------------------

class Frame:
    """A level's frame: its origin in BNG metres."""

    def __init__(self, origin_e, origin_n):
        self.e0, self.n0 = float(origin_e), float(origin_n)

    def to_bng(self, x_cm, y_cm):
        return self.e0 + x_cm / 100.0, self.n0 - y_cm / 100.0

    def to_level(self, e, n):
        return (e - self.e0) * 100.0, (self.n0 - n) * 100.0


def bearing(yaw_deg):
    """Grid bearing (0 north, 90 east) of a level yaw (0 east, 90 south)."""
    return (yaw_deg + 90.0) % 360.0


def yaw_of(bearing_deg):
    """The level yaw, in (-180, 180], of a grid bearing."""
    y = (bearing_deg - 90.0) % 360.0
    return y - 360.0 if y > 180.0 else y


def compass(bearing_deg):
    return COMPASS[int(((bearing_deg % 360.0) + 22.5) // 45.0) % 8]


def grid_letters(e, n):
    if not (0 <= e < GRID_E_MAX and 0 <= n < GRID_N_MAX):
        raise PlaceError(f"E {e:.0f} N {n:.0f} is off the National Grid")
    e100, n100 = int(e // 100000), int(n // 100000)
    first = (19 - n100) - (19 - n100) % 5 + (e100 + 10) // 5
    second = (19 - n100) * 5 % 25 + e100 % 5
    return GRID_LETTERS[first] + GRID_LETTERS[second]


def grid_ref(e, n):
    """'TQ 47312 21534': the 1 m square the point lies in."""
    return f"{grid_letters(e, n)} {int(e % 100000):05d} {int(n % 100000):05d}"


def _square(letters):
    for e100 in range(GRID_E_MAX // 100000):
        for n100 in range(GRID_N_MAX // 100000):
            if grid_letters(e100 * 100000, n100 * 100000) == letters:
                return e100 * 100000, n100 * 100000
    raise PlaceError(f"no 100 km square {letters!r}")


_NUM = r"-?\d+(?:\.\d+)?"


def parse_bng(text):
    """(E, N) from 'E N', 'E,N' (metres) or a grid reference ('TQ 47312 21534', 'TQ4731221534', 'tq 473 215')."""
    t = str(text).strip()
    m = re.fullmatch(r"([A-Za-z]{2})\s*(\d+)\s*(\d*)", t)
    if m:
        letters, a, b = m.group(1).upper(), m.group(2), m.group(3)
        digits = a + b
        if not b and len(a) % 2 == 0 and len(a) >= 2:  # one run of digits: split in half
            a, b = digits[: len(digits) // 2], digits[len(digits) // 2:]
        if len(a) != len(b) or not 1 <= len(a) <= 5:
            raise PlaceError(f"{text!r}: a grid reference wants as many easting as northing digits, 1-5 each")
        e0, n0 = _square(letters)
        unit = 10 ** (5 - len(a))
        return float(e0 + int(a) * unit), float(n0 + int(b) * unit)
    m = re.fullmatch(rf"({_NUM})\s*[,\s]\s*({_NUM})", t)
    if m:
        e, n = float(m.group(1)), float(m.group(2))
        grid_letters(e, n)  # raises off the grid
        return e, n
    raise PlaceError(f"{text!r}: want 'E N' in metres (e.g. 547400 120750) or a grid reference (TQ 47400 20750)")


def parse_camera(text):
    """A camera file's "camera": 'x,y,z,pitch,yaw' (world-level cm and degrees) -> five floats."""
    parts = [p for p in re.split(r"[,\s]+", str(text).strip()) if p]
    try:
        if len(parts) != 5:
            raise ValueError
        return tuple(float(p) for p in parts)
    except ValueError:
        raise PlaceError(f"{text!r}: want x,y,z,pitch,yaw (world-level cm and degrees, as a camera file's "
                         f"\"camera\")") from None


# --- the regions ----------------------------------------------------------------------------------------------------

def region_box(manifest):
    """(W, S, E, N) of a region's manifest, from its origin and extent."""
    c = manifest["coordinates"]
    o, x, y = c["origin_bng"], c["extent_local_m"]["x_east"], c["extent_local_m"]["y_north"]
    return o["e"] + x[0], o["n"] + y[0], o["e"] + x[1], o["n"] + y[1]


def region_at(e, n, boxes):
    """The id of the first region whose box holds the point (edges count), else None. boxes: [(id, (W, S, E, N))]."""
    for rid, (w, s, ea, no) in boxes:
        if w <= e <= ea and s <= n <= no:
            return rid
    return None


class LatLonFit:
    """Latitude and longitude as affine functions of E and N, fitted to the regions' origins (each region's manifest
    gives its origin in both). Over a town a few km across the fit is good to well under a metre: enough to find a
    screenshot's place on a map (#13)."""

    def __init__(self, samples):
        """samples: [(E, N, lat, lon)], at least three not in a line."""
        if len(samples) < 3:
            raise PlaceError("a latitude-longitude fit needs three points or more")
        self.e0, self.n0 = samples[0][0], samples[0][1]
        rows = [(1.0, (e - self.e0) / 1000.0, (n - self.n0) / 1000.0) for e, n, _, _ in samples]  # km: well scaled
        self.lat = _least_squares(rows, [s[2] for s in samples])
        self.lon = _least_squares(rows, [s[3] for s in samples])
        self.residual_m = max(_metres(self(e, n), (la, lo)) for e, n, la, lo in samples)

    def __call__(self, e, n):
        r = (1.0, (e - self.e0) / 1000.0, (n - self.n0) / 1000.0)
        return sum(a * b for a, b in zip(self.lat, r)), sum(a * b for a, b in zip(self.lon, r))

    def grid_north(self):
        """True bearing (degrees) of grid north here: add it to a grid bearing for a true one (Street View's)."""
        lat = self.lat[0]
        north = self.lat[2] * _m_per_deg_lat(lat)
        east = self.lon[2] * _m_per_deg_lon(lat)
        return math.degrees(math.atan2(east, north))


def _m_per_deg_lat(lat):
    p = math.radians(lat)
    return 111132.954 - 559.822 * math.cos(2 * p) + 1.175 * math.cos(4 * p)


def _m_per_deg_lon(lat):
    p = math.radians(lat)
    return 111412.84 * math.cos(p) - 93.5 * math.cos(3 * p)


def _metres(a, b):
    lat = (a[0] + b[0]) / 2
    return math.hypot((a[0] - b[0]) * _m_per_deg_lat(lat), (a[1] - b[1]) * _m_per_deg_lon(lat))


def _least_squares(rows, values):
    """Solve rows @ x ~= values (3 unknowns) by the normal equations."""
    m = [[sum(r[i] * r[j] for r in rows) for j in range(3)] + [sum(r[i] * v for r, v in zip(rows, values))]
         for i in range(3)]
    for c in range(3):  # Gauss-Jordan with partial pivoting
        p = max(range(c, 3), key=lambda k: abs(m[k][c]))
        if abs(m[p][c]) < 1e-12:
            raise PlaceError("the fit's points lie in a line")
        m[c], m[p] = m[p], m[c]
        for k in range(3):
            if k != c:
                f = m[k][c] / m[c][c]
                m[k] = [a - f * b for a, b in zip(m[k], m[c])]
    return [m[i][3] / m[i][i] for i in range(3)]


# --- the world: its regions, places and frames ----------------------------------------------------------------------

class World:
    """What the tools know of the built world: build/world/manifest.json and each region's manifest."""

    def __init__(self, world_manifest, region_manifests):
        self.world = world_manifest
        self.regions = region_manifests  # {id: manifest}
        self.order = [r["id"] for r in world_manifest["regions"] if r["id"] in region_manifests]
        self.names = {r["id"]: r.get("name", r["id"]) for r in world_manifest["regions"]}
        self.offsets = {r["id"]: r["offset_cm"] for r in world_manifest["regions"]}
        self.boxes = [(rid, region_box(region_manifests[rid])) for rid in self.order]
        samples = []
        for rid in self.order:
            c = region_manifests[rid]["coordinates"]
            if c.get("origin_wgs84"):
                samples.append((c["origin_bng"]["e"], c["origin_bng"]["n"], c["origin_wgs84"]["lat"],
                                c["origin_wgs84"]["lon"]))
        try:
            self.latlon = LatLonFit(samples)
        except PlaceError:
            self.latlon = None

    def world_frame(self):
        o = self.world["origin_bng"]
        return Frame(o["e"], o["n"])

    def frame(self, level_region=None):
        """The frame of the world level (level_region None) or of a region's own level."""
        if level_region is None:
            return self.world_frame()
        o = self.regions[level_region]["coordinates"]["origin_bng"]
        return Frame(o["e"], o["n"])

    def region_at(self, e, n):
        return region_at(e, n, self.boxes)

    def places(self, level_region=None):
        """The fast-travel list: [(region id, [place, ...])], a place {"label", "x", "y", "yaw", "pitch"} in the
        level's frame (cm, degrees) with "look_cm" (x, y) for a landmark (face it from wherever the player lands).
        The world level lists every region; a region's own level, that region alone."""
        out = []
        for rid in ([level_region] if level_region else self.order):
            m = self.regions[rid]
            dx, dy = (0.0, 0.0) if level_region else tuple(self.offsets[rid][:2])
            here = []
            ps = m.get("player_start")
            if ps:
                x, y, _ = ps["location_cm"]
                here.append({"label": "start (the walker's spawn)", "x": x + dx, "y": y + dy,
                             "yaw": ps["yaw_deg"], "pitch": 0.0})
            for vp in m.get("viewpoints", []):
                x, y, _ = vp["location_cm"]
                rot = vp["rotation_deg"]
                street = vp.get("street_level", False)
                here.append({"label": f"view {vp['id']}" + ("" if street else " (aerial: on the ground below)"),
                             "x": x + dx, "y": y + dy, "yaw": rot["yaw"], "pitch": rot["pitch"] if street else 0.0})
            names = [lm.get("name", lm["id"]) for lm in m.get("landmarks", [])]
            for lm, name in zip(m.get("landmarks", []), names):
                p = lm["local_m"]
                x, y = p["x_east"] * 100.0 + dx, -p["y_north"] * 100.0 + dy
                label = f"landmark {name}" + (f" ({lm['id']})" if names.count(name) > 1 else "")
                here.append({"label": label, "x": x, "y": y, "yaw": None, "pitch": 0.0, "look_cm": (x, y)})
            out.append((rid, here))
        return out


def level_region(level_name, world):
    """Which region's own level `level_name` is ('L_town_centre' -> 'town-centre'); None for the world level or an
    unknown one. PIE prefixes the name (UEDPIE_0_L_uckfield)."""
    name = re.sub(r"^UEDPIE_\d+_", "", level_name or "")
    for rid in world.order:
        if name == "L_" + rid.replace("-", "_"):
            return rid
    return None


def is_world_level(level_name, world):
    return re.sub(r"^UEDPIE_\d+_", "", level_name or "") == "L_" + world.world["world"].replace("-", "_")


# --- landing --------------------------------------------------------------------------------------------------------

RING_STEP_M = 1.0
MAX_SEARCH_M = 40.0


def landing(x_cm, y_cm, probe, step_m=RING_STEP_M, max_m=MAX_SEARCH_M):
    """The nearest spot to (x, y), in rings outward, where a ray straight down first meets walkable ground: never a
    roof (inside a building), a trunk or water. probe(x, y) -> (kind, z_cm) with kind "ground", or anything else for
    a spot to skip ("building", "tree", "water", "other", None for nothing under it). Returns (x, y, z) or None."""
    r = 0.0
    while r <= max_m + 1e-9:
        n = 1 if r == 0 else max(8, int(round(2 * math.pi * r / step_m)))
        for i in range(n):
            a = 2 * math.pi * i / n
            x, y = x_cm + r * 100.0 * math.cos(a), y_cm + r * 100.0 * math.sin(a)
            kind, z = probe(x, y)
            if kind == "ground":
                return x, y, z
        r += step_m
    return None


def face(from_xy, to_xy):
    """The level yaw from one point to another (cm)."""
    return math.degrees(math.atan2(to_xy[1] - from_xy[1], to_xy[0] - from_xy[0]))


# --- what the overlay says, and what the copy key copies -------------------------------------------------------------

BUILD_TAG = "vuckfield_build"  # the actor each level carries its own build on (vuckfield_ue._stamp_build)
COMMIT = re.compile(r"^[0-9a-f]{7,40}\+?$")  # a commit as vuckfield_ue._commit gives it: "+" for changed files


def build_tags(commit, started):
    """The stamp's tags: BUILD_TAG, `commit=<sha>` ("unknown" if git could not tell) and `built=<ISO time>`."""
    return [BUILD_TAG, f"commit={commit or 'unknown'}", f"built={started}"]


def build_from_tags(tags):
    """{"commit", "built", "from": "level"} from a stamp's tags (build_tags'); None if they are no stamp."""
    tags = [str(t) for t in tags or ()]
    if BUILD_TAG not in tags:
        return None
    kv = dict(t.split("=", 1) for t in tags if "=" in t)
    return {"commit": kv.get("commit") or "unknown", "built": kv.get("built", "").replace("T", " ")[:16],
            "from": "level"}


def readout(world, frame, level_name, cam_cm, rot, ground_z_cm, build):
    """Every number the overlay shows, from the view (camera location cm; rot (pitch, yaw)), the ground's height under
    it (cm or None) and the build ({"commit", "built"} or None)."""
    x, y, z = cam_cm
    pitch, yaw = rot
    e, n = frame.to_bng(x, y)
    b = bearing(yaw)
    r = {"e": e, "n": n, "eye_od_m": z / 100.0, "ground_od_m": None if ground_z_cm is None else ground_z_cm / 100.0,
         "bearing": b, "compass": compass(b), "pitch": pitch, "yaw": yaw, "x": x, "y": y, "z": z,
         "level": re.sub(r"^UEDPIE_\d+_", "", level_name or "?"), "region": world.region_at(e, n),
         "build": build or {}}
    try:
        r["grid_ref"] = grid_ref(round(e, 1), round(n, 1))  # the square of the numbers shown beside it
    except PlaceError:
        r["grid_ref"] = "off the grid"
    if world.latlon:
        r["lat"], r["lon"] = world.latlon(e, n)
        r["true_bearing"] = (b + world.latlon.grid_north()) % 360.0
    wx, wy = world.world_frame().to_level(e, n)
    r["world_cm"] = (wx, wy, z)
    return r


KEYS_LINE = "F6 hide   F7 copy view   Tab travel   console: py vf.py help"


def overlay_lines(r, world, keys_line=KEYS_LINE):
    lat = (f"lat {r['lat']:.5f}  lon {abs(r['lon']):.5f} {'E' if r['lon'] >= 0 else 'W'}" if "lat" in r else "")
    ground = "?" if r["ground_od_m"] is None else f"{r['ground_od_m']:.1f}"
    above = "" if r["ground_od_m"] is None else f"  ({r['eye_od_m'] - r['ground_od_m']:.1f} m up)"
    true = f"  (true {r['true_bearing']:.0f}°)" if "true_bearing" in r else ""
    region = r["region"] or "outside the regions"
    name = world.names.get(r["region"], "") if r["region"] else ""
    build = r["build"]
    return [
        f"BNG  E {r['e']:.1f}  N {r['n']:.1f}    {r['grid_ref']}",
        lat,
        f"ground {ground} m OD    eye {r['eye_od_m']:.1f} m OD{above}",
        f"facing {r['bearing']:.0f}° {r['compass']} grid{true}    pitch {r['pitch']:.1f}°",
        f"Unreal  x {r['x']:.0f}  y {r['y']:.0f}  z {r['z']:.0f} cm   pitch {r['pitch']:.1f}  yaw {r['yaw']:.1f}",
        f"level {r['level']}    region {region}" + (f" ({name})" if name and name != region else ""),
        f"build {build.get('commit') or 'unknown'}  {build.get('built') or ''}".rstrip(),
        keys_line,
    ]


def camera_entries(r):
    """The view as camera-file entries (world-builder/cameras, unreal/Scripts/cameras.py) and a BNG line: what the copy
    key puts on the clipboard. ASCII only."""
    gr = r["grid_ref"]
    # the square and the bearing: two views copied at one spot facing two ways can share a camera file
    ident = f"{re.sub(r'[^a-z0-9]+', '-', gr.lower()).strip('-') or 'here'}-{round(r['bearing']) % 360:03d}"
    note = f"{r['region'] or 'outside the regions'}, {gr}"
    wx, wy, wz = r["world_cm"]
    cam = {"id": ident, "camera": f"{wx:.0f},{wy:.0f},{wz:.0f},{r['pitch']:.1f},{r['yaw']:.1f}", "note": note}
    bng = {"id": f"{ident}-bng", "from": f"{r['e']:.1f},{r['n']:.1f},{r['eye_od_m']:.1f}aod",
           "bearing": round(r["bearing"], 1), "pitch": round(r["pitch"], 1), "note": note}
    parts = [f"BNG {r['e']:.1f} {r['n']:.1f} ({gr})"]
    if "lat" in r:
        parts.append(f"lat {r['lat']:.5f} lon {r['lon']:.5f}")
    if r["ground_od_m"] is not None:
        parts.append(f"ground {r['ground_od_m']:.1f} m OD")
    parts.append(f"eye {r['eye_od_m']:.1f} m OD")
    parts.append(f"bearing {r['bearing']:.0f} {r['compass']} grid" +
                 (f" (true {r['true_bearing']:.0f})" if "true_bearing" in r else ""))
    parts.append(f"pitch {r['pitch']:.1f}")
    parts.append(f"{r['level']}, build {r['build'].get('commit') or 'unknown'}")
    return "\n".join([json.dumps(cam) + ",", json.dumps(bng), ", ".join(parts)])


# --- the fast-travel list -------------------------------------------------------------------------------------------

class TravelMenu:
    """The list behind the travel key: one row per region, and the places of the one region opened. Up/Down move,
    Right or Enter on a region opens it (closing any other), Left goes back to the region and closes it, Enter on a
    place chooses it."""

    def __init__(self, places, names, start_region=None):
        self.places = places  # [(rid, [place])]
        self.names = names
        self.open_rid = start_region if any(rid == start_region for rid, _ in places) else None
        self.cursor = 0
        if self.open_rid:
            self.cursor = next(i for i, row in enumerate(self.rows()) if row == ("region", self.open_rid, None))

    def rows(self):
        out = []
        for rid, here in self.places:
            out.append(("region", rid, None))
            if rid == self.open_rid:
                out += [("place", rid, p) for p in here]
        return out

    def at(self):
        rows = self.rows()
        return rows[min(self.cursor, len(rows) - 1)] if rows else None

    def key(self, name):
        """A key's effect: returns a place when one is chosen, else None."""
        rows = self.rows()
        if not rows:
            return None
        kind, rid, place = self.at()
        if name == "Up":
            self.cursor = (self.cursor - 1) % len(rows)
        elif name == "Down":
            self.cursor = (self.cursor + 1) % len(rows)
        elif name in ("Right", "Enter") and kind == "region":
            self.open_rid = None if (name == "Enter" and self.open_rid == rid) else rid
            self.cursor = next(i for i, row in enumerate(self.rows()) if row == ("region", rid, None))
        elif name == "Left":
            self.open_rid = None
            self.cursor = next(i for i, row in enumerate(self.rows()) if row == ("region", rid, None))
        elif name == "Enter" and kind == "place":
            return place
        return None

    def lines(self, height=18):
        rows = self.rows()
        top = max(0, min(self.cursor - height // 2, len(rows) - height))
        out = ["Travel: Up/Down, Right opens, Left closes, Enter goes; the travel key again shuts"]
        for i, (kind, rid, place) in enumerate(rows[top: top + height], start=top):
            mark = "> " if i == self.cursor else "  "
            if kind == "region":
                name = self.names.get(rid, rid)
                out.append(f"{mark}{'-' if rid == self.open_rid else '+'} {rid}" + (f"  ({name})" if name != rid else ""))
            else:
                out.append(f"{mark}     {place['label']}")
        if top + height < len(rows):
            out.append(f"  ... {len(rows) - top - height} more")
        return out
