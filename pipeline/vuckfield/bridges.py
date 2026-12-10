"""Bridge decks: roads that cross gaps the LIDAR ground model has removed.

The EA DTM is bare earth, so bridges are cut out of it: the High Street over the River Uck drops from a
20.1 m deck to the 15.7 m river bed, and the cut runs a few metres past the bridge's OSM ends. The DSM
(surface) keeps the deck, but also keeps trees and vehicles (a footbridge in town-centre reads 24.7 m
under canopy, on an 18.9 m deck), so it only decides WHERE the ground is trustworthy, never the height.

For each OSM `bridge=*` way, follow the road outward onto its approaches and stop at the first place
on each side where ground and surface agree again (an abutment). The deck runs straight between the
ground heights there and never below the ground. Only the ways of that road follow the deck, so a path
passing under the bridge stays on the ground.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import shapely
from shapely.geometry import LineString
from shapely.ops import substring

from .osm import Way

EXTEND_M = 25.0       # how far past the bridge's ends to look for an abutment
AGREE_M = 0.25        # ground and surface this close: the ground is the real road surface
STEP_M = 1.0
CORRIDOR_PAD_M = 1.5  # beyond the road's half-width, so ribbon edge vertices are covered


def is_bridge(way: Way) -> bool:
    return way.tags.get("bridge", "no") not in ("no", "")


@dataclass(frozen=True)
class Deck:
    bridge_id: int
    way_ids: frozenset[int]   # the bridge and the approach ways that share its deck
    line: LineString          # centreline of bridge + approaches, BNG
    c0: float                 # abutment chainages along `line`
    c1: float
    z0: float                 # ground heights at the abutments
    z1: float
    half_width: float

    def footprint(self):
        """Where the deck carries the road (BNG): its span between the abutments, the road's width across."""
        return substring(self.line, self.c0, self.c1).buffer(self.half_width, cap_style="flat")

    def heights(self, e: np.ndarray, n: np.ndarray) -> np.ndarray:
        """Deck height where (e, n) lies on this deck, else NaN."""
        pts = shapely.points(np.asarray(e, dtype=float), np.asarray(n, dtype=float))
        c = shapely.line_locate_point(self.line, pts)
        d = shapely.distance(self.line, pts)
        on = (c >= self.c0) & (c <= self.c1) & (d <= self.half_width + CORRIDOR_PAD_M)
        t = np.clip((c - self.c0) / max(self.c1 - self.c0, 1e-9), 0, 1)
        return np.where(on, self.z0 + (self.z1 - self.z0) * t, np.nan)

    def as_dict(self) -> dict:
        return {"bridge_way": self.bridge_id, "ways": sorted(self.way_ids), "span_m": round(self.c1 - self.c0, 1),
                "deck_ends_m": [round(self.z0, 2), round(self.z1, 2)]}


class DeckedSurface:
    """A terrain surface that, for one road's ways, rides over the decks it crosses."""

    def __init__(self, surface, decks: list[Deck]):
        self.surface, self.decks = surface, decks

    def sample(self, e, n):
        ground = np.asarray(self.surface.sample(e, n), dtype=float)
        h = ground.copy()
        for deck in self.decks:
            z = deck.heights(e, n)
            h = np.where(np.isfinite(z), np.maximum(z, h), h)
        return h if h.ndim else float(h)


def _key(p) -> tuple[float, float]:
    return round(p[0], 2), round(p[1], 2)


def _unit(a, b) -> np.ndarray:
    v = np.subtract(b, a)
    return v / (np.linalg.norm(v) or 1.0)


def _extend(coords: list, ends: dict, used: set[int], at_end: bool, by_id: dict) -> tuple[list, list[int]]:
    """Walk outward from one end of `coords` along connected ways (straightest continuation)."""
    added, ids, length = [], [], 0.0
    cur = list(coords)
    while length < EXTEND_M:
        p = cur[-1] if at_end else cur[0]
        heading = _unit(cur[-2], cur[-1]) if at_end else _unit(cur[1], cur[0])  # outward travel direction
        best, best_dot = None, 0.5  # continuation must be within 60 degrees of straight on
        for wid in ends.get(_key(p), []):
            if wid in used:
                continue
            wc = by_id[wid].coords
            wc = wc if _key(wc[0]) == _key(p) else wc[::-1]  # oriented to leave p
            dot = float(np.dot(heading, _unit(wc[0], wc[1])))
            if dot > best_dot:
                best, best_dot = (wid, wc), dot
        if best is None:
            break
        wid, wc = best
        used.add(wid)
        ids.append(wid)
        length += LineString(wc).length
        if at_end:
            cur = cur + list(wc[1:])
        else:
            cur = list(wc[::-1][:-1]) + cur
    return cur, ids


def _agreement(line: LineString, c: float, half_width: float, surface, dsm, inside) -> bool:
    p = line.interpolate(c)
    if not inside(p.x, p.y):  # the drawn surface clamps outside the region: its heights there mean nothing
        return False
    a, b = line.interpolate(max(c - 0.5, 0.0)), line.interpolate(min(c + 0.5, line.length))
    t = _unit((a.x, a.y), (b.x, b.y))
    nrm = np.array([-t[1], t[0]])  # across the road
    offs = np.linspace(-1, 1, 5) * max(half_width - 0.5, 0.0)
    s = float(np.median(dsm.sample(p.x + offs * nrm[0], p.y + offs * nrm[1])))
    return abs(s - float(surface.sample(p.x, p.y))) < AGREE_M


def _abutment(line: LineString, start: float, stop: float, half_width: float, surface, dsm, inside) -> float:
    """First chainage from `start` toward `stop` (at most EXTEND_M away) where two consecutive samples
    agree; else `start`, the bridge's own end."""
    step = STEP_M if stop >= start else -STEP_M
    stop = min(stop, start + EXTEND_M) if step > 0 else max(stop, start - EXTEND_M)
    cs = np.arange(start, stop + step / 2, step)
    ok = [_agreement(line, float(c), half_width, surface, dsm, inside) for c in cs]
    for i in range(len(cs) - 1):
        if ok[i] and ok[i + 1]:
            return float(cs[i])
    return float(start)


def find_decks(roads: list[Way], surface, dsm, width_of, region, beyond=None, reach: float = 0.0) -> list[Deck]:
    """roads: the drawn road ways (OSM already shifted). width_of(way) -> full width in metres.
    Only bridges that cross the region get a deck, and with `reach`, those whose deck's footprint comes within it of
    the region too (the footprint runs on past the bridge way to its abutments, up to EXTEND_M). build.py passes the
    street plan's reach (streets.REACH_M): the plan reads the roads, and their decks, that far past the edge (a
    mitred box, as here), and levelling and the ground kept from rising (`spare`) read what it reads and every deck
    found, so a bridge just past a seam must be a deck to both regions (#32: ringles-cross's track bridge 10 m south of
    budletts' edge was a deck only to ringles-cross, and the seam's terrain stepped 0.010 m). beyond
    (meshes.GroundBeyond): the ground past the region's edge (its grid carried on over the DTM, D41), so a bridge
    running out of the region finds its abutment there (Rocks Road over the A22 at west-park's edge sat 3.4 m low on
    the clamped edge); without it heights outside the region are not known."""
    bbox = shapely.box(region.min_e, region.min_n, region.max_e, region.max_n)
    near = bbox.buffer(reach, join_style="mitre") if reach > 0 else bbox
    if beyond is not None:
        surface = beyond

    def inside(e, n):
        if beyond is not None:
            return bool(beyond.covers(e, n))
        return region.min_e <= e <= region.max_e and region.min_n <= n <= region.max_n

    by_id = {w.id: w for w in roads}
    ends: dict[tuple[float, float], list[int]] = {}
    for w in roads:
        for p in (w.coords[0], w.coords[-1]):
            ends.setdefault(_key(p), []).append(w.id)
    decks = []
    for b in roads:
        if not is_bridge(b) or len(b.coords) < 2:
            continue
        half = width_of(b) / 2.0
        # every footprint that can come near: it runs on up to EXTEND_M along the approaches past the bridge way, and
        # its corners lie half the road's width off that line (where an approach bends, further out than EXTEND_M, #137)
        if reach > 0 and not b.line().intersects(bbox.buffer(reach + EXTEND_M + half, join_style="mitre")):
            continue
        if reach <= 0 and not b.line().intersects(bbox):
            continue
        used = {b.id}
        coords, after = _extend(b.coords, ends, used, True, by_id)
        coords, before = _extend(coords, ends, used, False, by_id)
        line = LineString(coords)
        b_start = line.project(shapely.Point(b.coords[0]))
        b_end = line.project(shapely.Point(b.coords[-1]))
        lo, hi = min(b_start, b_end), max(b_start, b_end)
        c0 = _abutment(line, lo, 0.0, half, surface, dsm, inside)
        c1 = _abutment(line, hi, line.length, half, surface, dsm, inside)
        z0 = float(surface.sample(*line.interpolate(c0).coords[0]))
        z1 = float(surface.sample(*line.interpolate(c1).coords[0]))
        deck = Deck(b.id, frozenset([b.id, *after, *before]), line, c0, c1, z0, z1, half)
        if b.line().intersects(bbox) or deck.footprint().intersects(near):
            decks.append(deck)
    return decks


def decks_for(way: Way, decks: list[Deck]) -> list[Deck]:
    return [d for d in decks if way.id in d.way_ids]
