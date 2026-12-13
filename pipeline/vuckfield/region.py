"""Region definitions: the unit of work for building the world.

A region is a rectangle in British National Grid (EPSG:27700) metres with a
local origin. Every generated asset for a region is expressed relative to that
origin so Unreal never has to deal with six-figure coordinates.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from pyproj import Transformer

REPO_ROOT = Path(__file__).resolve().parents[2]
REGIONS_DIR = REPO_ROOT / "regions"
CACHE_DIR = REPO_ROOT / "data" / "cache"
BUILD_DIR = REPO_ROOT / "build" / "regions"

_to_bng = Transformer.from_crs(4326, 27700, always_xy=True)
_to_wgs = Transformer.from_crs(27700, 4326, always_xy=True)


def lonlat_to_bng(lon: float, lat: float) -> tuple[float, float]:
    return _to_bng.transform(lon, lat)


def bng_to_lonlat(e: float, n: float) -> tuple[float, float]:
    return _to_wgs.transform(e, n)


@dataclass(frozen=True)
class Region:
    id: str
    name: str
    min_e: float
    min_n: float
    max_e: float
    max_n: float
    origin_e: float
    origin_n: float
    mesh_spacing_m: float
    landmarks: list[dict] = field(default_factory=list)
    acceptance: list[str] = field(default_factory=list)
    # Where the editor camera and PlayerStart go: {"from": landmark id, "look_at": landmark id}
    start_view: dict | None = None
    # Camera spots for automated screenshots; see viewpoints.py
    viewpoints: list[dict] = field(default_factory=list)
    # Walking routes for the in-editor walk test; see routes.py
    walks: list[dict] = field(default_factory=list)
    # Roads moved onto the floor of the sunken lane they run in (#19 step (a)); see floors.py
    road_floors: list[dict] = field(default_factory=list)
    # Strips where no pavement band is drawn: a bank stands on it that the 2 m grid cannot draw (#97); see
    # streets.kept_strips
    no_pavement: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls, region_id: str) -> "Region":
        path = REGIONS_DIR / f"{region_id}.json"
        raw = json.loads(path.read_text())
        bbox, origin = raw["bbox_bng"], raw["origin_bng"]
        region = cls(
            id=raw["id"],
            name=raw["name"],
            min_e=bbox["min_e"],
            min_n=bbox["min_n"],
            max_e=bbox["max_e"],
            max_n=bbox["max_n"],
            origin_e=origin["e"],
            origin_n=origin["n"],
            mesh_spacing_m=raw["terrain"]["mesh_spacing_m"],
            landmarks=raw.get("landmarks", []),
            acceptance=raw.get("acceptance", []),
            start_view=raw.get("start_view"),
            viewpoints=raw.get("viewpoints", []),
            walks=raw.get("walks", []),
            road_floors=raw.get("road_floors", []),
            no_pavement=raw.get("no_pavement", []),
        )
        region.validate()
        return region

    def validate(self) -> None:
        if not (self.min_e < self.max_e and self.min_n < self.max_n):
            raise ValueError(f"{self.id}: bbox is empty or inverted")
        if not (self.min_e <= self.origin_e <= self.max_e and self.min_n <= self.origin_n <= self.max_n):
            raise ValueError(f"{self.id}: origin lies outside bbox")
        # OSM API /map refuses areas over 0.25 sq deg; keep regions well inside that.
        if (self.max_e - self.min_e) * (self.max_n - self.min_n) > 4_000_000:
            raise ValueError(f"{self.id}: region larger than 4 km^2; split it")
        for lm in self.landmarks:
            e, n = lonlat_to_bng(lm["lon"], lm["lat"])
            if not (self.min_e <= e <= self.max_e and self.min_n <= n <= self.max_n):
                raise ValueError(f"{self.id}: landmark {lm['id']!r} lies outside bbox")

        if self.start_view is not None:
            if not isinstance(self.start_view, dict):
                raise ValueError(f"{self.id}: start_view must be an object {{from, look_at}}")
            ids = {lm["id"] for lm in self.landmarks}
            bad = [k for k in ("from", "look_at") if self.start_view.get(k) not in ids]
            if bad:
                raise ValueError(f"{self.id}: start_view {bad} must name landmarks")

        ids = [v.get("id") for v in self.viewpoints]
        if len(set(ids)) != len(ids) or "overview" in ids or not all(isinstance(i, str) and i for i in ids):
            raise ValueError(f"{self.id}: viewpoint ids must be unique, non-empty and not 'overview'")
        for v in self.viewpoints:  # the camera must stand in the region; it may look across a seam
            e, n = v["from"]
            if not (self.min_e <= e <= self.max_e and self.min_n <= n <= self.max_n):
                raise ValueError(f"{self.id}: viewpoint {v['id']!r} from lies outside bbox")

        for f in self.road_floors:  # a stretch belongs to the region whose box holds its line's middle
            pts = f.get("floor") or []
            ways = f.get("ways") or []
            if len(pts) < 2 or not ways or not all(isinstance(i, int) for i in ways):
                raise ValueError(f"{self.id}: road_floors entry {f.get('road')!r} needs ways (OSM ids) and a floor line")
            width = f.get("floor_width_m")  # the floor's width, as the tool read it: room for pavements? (#85)
            if isinstance(width, bool) or not isinstance(width, (int, float)) or not width > 0:
                raise ValueError(f"{self.id}: road_floors entry {f.get('road')!r} needs floor_width_m (metres)")
            e, n = pts[len(pts) // 2]
            if not (self.min_e <= e <= self.max_e and self.min_n <= n <= self.max_n):
                raise ValueError(f"{self.id}: road_floors entry {f.get('road')!r} lies outside bbox")

        for s in self.no_pavement:  # as road_floors: a stretch belongs to the region whose box holds its middle
            pts, ways, why = s.get("kerb") or [], s.get("ways") or [], s.get("why")
            if (len(pts) < 2 or not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in pts) or not ways
                    or not all(isinstance(i, int) and not isinstance(i, bool) for i in ways) or not why):
                raise ValueError(f"{self.id}: no_pavement entry {s.get('road')!r} needs ways (OSM ids), a kerb line "
                                 f"and why")
            e, n = pts[len(pts) // 2]
            if not (self.min_e <= e <= self.max_e and self.min_n <= n <= self.max_n):
                raise ValueError(f"{self.id}: no_pavement entry {s.get('road')!r} lies outside bbox")

        walk_ids = [w.get("id") for w in self.walks]
        if len(set(walk_ids)) != len(walk_ids) or not all(isinstance(i, str) and i for i in walk_ids):
            raise ValueError(f"{self.id}: walk ids must be unique and non-empty")
        for w in self.walks:
            for key in ("from", "to"):
                e, n = w[key]
                if not (self.min_e <= e <= self.max_e and self.min_n <= n <= self.max_n):
                    raise ValueError(f"{self.id}: walk {w['id']!r} {key} lies outside bbox")

    def bbox_lonlat(self, margin_m: float = 0.0) -> tuple[float, float, float, float]:
        """(min_lon, min_lat, max_lon, max_lat) enclosing the BNG rectangle."""
        corners = [
            bng_to_lonlat(e, n)
            for e in (self.min_e - margin_m, self.max_e + margin_m)
            for n in (self.min_n - margin_m, self.max_n + margin_m)
        ]
        lons, lats = zip(*corners)
        return min(lons), min(lats), max(lons), max(lats)

    def to_local(self, e: float, n: float) -> tuple[float, float]:
        """BNG metres -> local metres (x east, y north) from the region origin."""
        return e - self.origin_e, n - self.origin_n

    @property
    def cache_dir(self) -> Path:
        return CACHE_DIR / self.id

    @property
    def build_dir(self) -> Path:
        return BUILD_DIR / self.id
