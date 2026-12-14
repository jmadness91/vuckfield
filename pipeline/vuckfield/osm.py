"""Minimal OSM XML reader: just the ways we turn into geometry."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize

from .region import Region, lonlat_to_bng


@dataclass
class Way:
    """An OSM way, or one outer ring of a multipolygon relation (then id = -(relation id + k * 10**10),
    tags are the relation's, and `holes` are its inner rings, e.g. courtyards)."""
    id: int
    tags: dict[str, str]
    coords: list[tuple[float, float]]  # BNG metres
    holes: list[list[tuple[float, float]]] = field(default_factory=list)
    replaces: tuple[int, ...] = ()     # member ways this relation building supersedes

    @property
    def closed(self) -> bool:
        return len(self.coords) >= 4 and self.coords[0] == self.coords[-1]

    def line(self) -> LineString:
        return LineString(self.coords)

    def polygon(self) -> Polygon:
        return Polygon(self.coords, self.holes)


def _ways(root) -> list[Way]:
    nodes: dict[str, tuple[float, float]] = {}
    for n in root.iter("node"):
        nodes[n.get("id")] = lonlat_to_bng(float(n.get("lon")), float(n.get("lat")))
    ways = []
    for w in root.iter("way"):
        refs = [nd.get("ref") for nd in w.iter("nd")]
        if any(r not in nodes for r in refs) or len(refs) < 2:
            continue  # partially outside the download; the API includes all nodes, so rare
        tags = {t.get("k"): t.get("v") for t in w.iter("tag")}
        ways.append(Way(int(w.get("id")), tags, [nodes[r] for r in refs]))
    return ways


def read_ways(path: Path) -> list[Way]:
    root = ET.parse(path).getroot()
    ways = _ways(root)
    return ways + _relation_buildings(root, {w.id: w for w in ways})


def read_areas(path: Path, want) -> list[Way]:
    """Areas whose tags `want` accepts: closed ways, and the outer rings (with their holes) of multipolygon relations
    whose members all came with the download (land cover and buildings, for ground.py)."""
    root = ET.parse(path).getroot()
    ways = _ways(root)
    return [w for w in ways if w.closed and want(w.tags)] + _relation_buildings(root, {w.id: w for w in ways}, want)


def _relation_buildings(root, ways: dict[int, Way], want=lambda tags: "building" in tags) -> list[Way]:
    """Buildings (or other areas `want` accepts) mapped as multipolygon relations: assemble outer rings (possibly
    split over several ways) and give each the inner rings inside it as holes. Relations with members outside the
    download are skipped, like partial ways."""
    out = []
    for r in root.iter("relation"):
        tags = {t.get("k"): t.get("v") for t in r.iter("tag")}
        if tags.get("type") != "multipolygon" or not want(tags):
            continue
        members = [(int(m.get("ref")), m.get("role") or "outer") for m in r.iter("member") if m.get("type") == "way"]
        if not members or any(ref not in ways for ref, _ in members):
            continue
        outer_ids = tuple(ref for ref, role in members if role == "outer")
        outers = list(polygonize([ways[ref].line() for ref in outer_ids]))
        inners = list(polygonize([ways[ref].line() for ref, role in members if role == "inner"]))
        rid = int(r.get("id"))
        for k, outer in enumerate(sorted(outers, key=lambda p: -p.area)):
            holes = [list(i.exterior.coords) for i in inners if outer.contains(i.representative_point())]
            out.append(Way(-(rid + k * 10**10), tags, list(outer.exterior.coords), holes, outer_ids))
    return out


SHOP_AMENITIES = {"cafe", "restaurant", "pub", "bar", "fast_food", "bank", "pharmacy", "post_office",
                  "ice_cream", "bureau_de_change"}


def read_shop_points(path: Path) -> list[tuple[float, float]]:
    """BNG positions of OSM nodes that are shops or shop-like amenities (cafes, pubs, banks...)."""
    out = []
    for n in ET.parse(path).getroot().iter("node"):
        tags = {t.get("k"): t.get("v") for t in n.iter("tag")}
        if "shop" in tags or tags.get("amenity") in SHOP_AMENITIES:
            out.append(lonlat_to_bng(float(n.get("lon")), float(n.get("lat"))))
    return out


def read_points(path: Path, want) -> list[tuple[float, float, dict[str, str]]]:
    """BNG positions and tags of the OSM nodes whose tags `want` accepts (crossings and bus stops: cars.py)."""
    out = []
    for n in ET.parse(path).getroot().iter("node"):
        tags = {t.get("k"): t.get("v") for t in n.iter("tag")}
        if tags and want(tags):
            out.append((*lonlat_to_bng(float(n.get("lon")), float(n.get("lat"))), tags))
    return out


def roads(ways: list[Way]) -> list[Way]:
    return [w for w in ways if "highway" in w.tags and w.tags.get("area") != "yes"]


def buildings(ways: list[Way], region: Region) -> list[Way]:
    """Buildings whose centroid is in the region, half-open [min, max) so a centroid on a seam belongs to
    exactly one region. Pass RAW (unshifted) ways to decide ownership: each region shifts OSM by its own
    offset (D9), so shifted centroids near a seam disagree between neighbours (drawn twice or not at all)."""
    superseded = {i for w in ways for i in w.replaces}  # a relation's outer way tagged as a building too
    out = []
    for w in ways:
        if "building" not in w.tags or not w.closed or w.id in superseded:
            continue
        poly = w.polygon()
        if not poly.is_valid or poly.area < 4.0:
            continue
        c = poly.centroid
        if region.min_e <= c.x < region.max_e and region.min_n <= c.y < region.max_n:
            out.append(w)
    return out
