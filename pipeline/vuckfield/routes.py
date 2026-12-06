"""Walking routes along the drawn road network, for the in-editor walk test and the player start.

A region lists walks as {"id", "from": [e, n], "to": [e, n]} (BNG, built frame). Each is resolved to the
shortest path over the road graph (OSM ways share nodes at junctions), resampled every STEP_M, with the
height of the road surface actually drawn there, bridge decks included (bridges.py).
"""
from __future__ import annotations

import heapq
import math

import numpy as np

from . import bridges, meshes
from .osm import Way
from .region import Region

STEP_M = 5.0
MAX_SNAP_M = 30.0


def _key(p) -> tuple[float, float]:
    return round(p[0], 2), round(p[1], 2)


class RoadGraph:
    def __init__(self, roads: list[Way]):
        self.adj: dict[tuple, list[tuple[tuple, float, Way]]] = {}
        for w in roads:
            for a, b in zip(w.coords[:-1], w.coords[1:]):
                ka, kb = _key(a), _key(b)
                if ka == kb:
                    continue
                d = math.dist(ka, kb)
                self.adj.setdefault(ka, []).append((kb, d, w))
                self.adj.setdefault(kb, []).append((ka, d, w))
        self.nodes = np.array(list(self.adj)) if self.adj else np.empty((0, 2))

    def nearest(self, e: float, n: float) -> tuple[tuple, float]:
        d = np.hypot(self.nodes[:, 0] - e, self.nodes[:, 1] - n)
        i = int(np.argmin(d))
        return (float(self.nodes[i, 0]), float(self.nodes[i, 1])), float(d[i])

    def shortest(self, a: tuple, b: tuple) -> list[tuple[tuple, tuple, Way]]:
        """Edges (from, to, way) of the shortest path a -> b; [] if unreachable."""
        dist, prev, heap = {a: 0.0}, {}, [(0.0, a)]
        while heap:
            d, u = heapq.heappop(heap)
            if u == b:
                break
            if d > dist[u]:
                continue
            for v, w_len, way in self.adj[u]:
                nd = d + w_len
                if nd < dist.get(v, math.inf):
                    dist[v], prev[v] = nd, (u, way)
                    heapq.heappush(heap, (nd, v))
        if b not in dist:
            return []
        edges, v = [], b
        while v != a:
            u, way = prev[v]
            edges.append((u, v, way))
            v = u
        return edges[::-1]


def _surface_z(way: Way, surface, decks, e, n) -> np.ndarray:
    mine = bridges.decks_for(way, decks)
    ground = bridges.DeckedSurface(surface, mine) if mine else surface
    lift = meshes.LIFT_FOOTWAY_M if way.tags.get("highway") in meshes.FOOTWAY_CLASSES else meshes.LIFT_ROAD_M
    return np.asarray(ground.sample(np.asarray(e), np.asarray(n)), dtype=float) + lift


def resolve(region: Region, surface, roads: list[Way], decks) -> list[dict]:
    """roads: drawn road ways (shifted). Returns manifest `walks`."""
    if not region.walks:
        return []
    graph = RoadGraph(roads)
    out = []
    for spec in region.walks:
        ends = []
        for key in ("from", "to"):
            node, d = graph.nearest(*map(float, spec[key]))
            if d > MAX_SNAP_M:
                raise ValueError(f"{region.id}: walk {spec['id']!r} {key} is {d:.0f} m from the road network")
            ends.append(node)
        edges = graph.shortest(*ends)
        if not edges:
            raise ValueError(f"{region.id}: walk {spec['id']!r} has no road route between its ends")
        pts, carry = [], 0.0  # carry: distance into the next edge where the next sample falls
        for u, v, way in edges:
            seg = math.dist(u, v)
            ts = np.arange(carry, seg, STEP_M)
            if len(ts):
                e = u[0] + (v[0] - u[0]) * ts / seg
                n = u[1] + (v[1] - u[1]) * ts / seg
                z = _surface_z(way, surface, decks, e, n)
                pts += list(zip(e, n, z))
                carry = ts[-1] + STEP_M - seg
            else:
                carry -= seg
        u, v, way = edges[-1]
        pts.append((v[0], v[1], float(_surface_z(way, surface, decks, [v[0]], [v[1]])[0])))
        length = sum(math.dist(u, v) for u, v, _ in edges)
        out.append({
            "id": spec["id"],
            "length_m": round(length, 1),
            "ways": len({w.id for _, _, w in edges}),
            "points_cm": [[round((e - region.origin_e) * 100, 1), round(-(n - region.origin_n) * 100, 1),
                           round(z * 100, 1)] for e, n, z in pts],
        })
    return out


def player_start(region: Region, surface, roads: list[Way], decks, landmarks: dict) -> dict | None:
    """Street-level spawn: the start_view landmark snapped onto the nearest road, facing look_at.
    landmarks: id -> manifest landmark entry (local_m)."""
    sv = region.start_view
    if not sv or not roads:
        return None
    a, b = landmarks[sv["from"]]["local_m"], landmarks[sv["look_at"]]["local_m"]
    e, n = a["x_east"] + region.origin_e, a["y_north"] + region.origin_n
    graph = RoadGraph(roads)
    best = None
    for u, nbrs in graph.adj.items():  # nearest point on any road segment, keeping its way for the height
        for v, _, way in nbrs:
            p, q = np.array(u), np.array(v)
            t = np.clip(np.dot([e, n] - p, q - p) / max(np.dot(q - p, q - p), 1e-12), 0, 1)
            c = p + t * (q - p)
            d = math.dist(c, (e, n))
            if best is None or d < best[0]:
                best = (d, c, way)
    _, (se, sn), way = best
    z = float(_surface_z(way, surface, decks, [se], [sn])[0])
    te, tn = b["x_east"] + region.origin_e, b["y_north"] + region.origin_n
    yaw = math.degrees(math.atan2(-(tn - sn) or 0.0, te - se))
    return {"location_cm": [round((se - region.origin_e) * 100, 1), round(-(sn - region.origin_n) * 100, 1),
                            round(z * 100, 1)], "yaw_deg": round(yaw, 2)}
