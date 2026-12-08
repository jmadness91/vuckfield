"""Contact sheets of the outline check (D44, D49, #41): each outline the point cloud judges, over its labels.

Usage (from pipeline/):
  python tools/outline_sheet.py OUT_DIR REGION [--verdicts redrawn,offset,...] [--ids ID,ID,...] [--per-page N]

Picks the region's own outlines with those verdicts (default: redrawn, offset, shared-walls, rejected), or the ids
given, and draws outlines within 4 m of each other in one panel, 12 panels a page, as OUT_DIR/REGION_<page>.png:
- the point cloud's labels: building orange, open ground light green, canopy only dark green, unknown grey;
- OSM's outline black (last 5 digits of its id, its verdict), the redrawn one red dashed, an offset one moved by its
  shift blue dotted; other buildings near it grey, and their redraws thin red;
- the title: the verdicts and every `why` (a rejected redraw's reason, `group: ...` for a group left, #41).
Totals only say how many; the sheet shows the shape faults (necks, staircases, run-ons, slits at shared walls).
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.colors as mc  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from shapely import affinity  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # this checkout's pipeline, not the venv's install

from vuckfield import align, build, meshes, osm, outlines, sources  # noqa: E402
from vuckfield.region import Region  # noqa: E402
from vuckfield.terrain import Terrain  # noqa: E402

BAD = ("redrawn", "offset", "shared-walls", "rejected")
NEAR_M = 4.0    # outlines this close share a panel
MARGIN_M = 6.0  # panel margin round them
COLOURS = mc.ListedColormap(["#dddddd", "#a6d96a", "#1a9641", "#fdae61"])  # UNKNOWN, OPEN, HIDDEN, BUILDING


def judged(region_id: str):
    """The region's buildings as the build sees them (OSM warped onto the LIDAR), the point classes, every building
    outline's check, and the ids the region owns."""
    region = Region.load(region_id)
    dtm = Terrain.from_geotiff(sources.fetch_dtm(region))
    dsm = Terrain.from_geotiff(sources.fetch_dsm(region))
    ways = osm.read_ways(sources.fetch_osm(region))
    owned = {w.id for w in osm.buildings(ways, region)}
    field, _ = build.shift_field(region, build.region_alignment(region, data=(ways, dtm, dsm)))
    ways = align.warp_ways(ways, field, densify_if=lambda w: "highway" in w.tags)
    pc = outlines.load(region.cache_dir, (region.min_e, region.min_n, region.max_e, region.max_n))
    if pc is None:
        sys.exit(f"{region_id}: no point classes (python tools/point_classes.py {region_id})")
    checks = outlines.check_all(ways, pc, meshes.road_width)
    polys = {w.id: shapely.make_valid(w.polygon()) for w in ways if "building" in w.tags and w.closed}
    return pc, checks, polys, owned


def panels(ids: list[int], polys: dict) -> list[list[int]]:
    """`ids` in clusters of outlines within NEAR_M of each other."""
    blobs = shapely.union_all([polys[i].buffer(NEAR_M / 2) for i in ids])
    blobs = list(getattr(blobs, "geoms", [blobs]))
    out = [[] for _ in blobs]
    for i in ids:
        out[max(range(len(blobs)), key=lambda b: blobs[b].intersection(polys[i]).area)].append(i)
    return [sorted(p) for p in out if p]


def draw(ax, ids, pc, checks, polys):
    u = shapely.union_all([polys[i] for i in ids])
    x0, y0, x1, y1 = u.buffer(MARGIN_M).bounds
    xs = np.arange(x0, x1, pc.res) + pc.res / 2
    ys = np.arange(y1, y0, -pc.res) - pc.res / 2
    X, Y = np.meshgrid(xs, ys)
    ax.imshow(pc.at(X, Y), extent=(x0, x1, y0, y1), cmap=COLOURS, vmin=0, vmax=3, interpolation="nearest")
    window = shapely.box(x0, y0, x1, y1)
    for j, q in polys.items():
        if j in ids or not q.intersects(window):
            continue
        for g in getattr(q, "geoms", [q]):
            ax.plot(*g.exterior.xy, color="#666666", lw=0.8)
        if j in checks and checks[j].outline is not None:
            ax.plot(*checks[j].outline.exterior.xy, color="r", lw=0.8, ls="--")
    for i in ids:
        k = checks.get(i)
        for g in getattr(polys[i], "geoms", [polys[i]]):
            ax.plot(*g.exterior.xy, color="k", lw=1.4)
        if k is not None and k.outline is not None:
            ax.plot(*k.outline.exterior.xy, color="r", lw=1.8, ls="--")
        if k is not None and k.shift is not None:
            moved = affinity.translate(polys[i], *k.shift)
            for g in getattr(moved, "geoms", [moved]):
                ax.plot(*g.exterior.xy, color="b", lw=1.4, ls=":")
        c = polys[i].representative_point()
        ax.text(c.x, c.y, f"{str(i)[-5:]}\n{k.verdict if k else '?'}", fontsize=6, ha="center", va="center")
    verdicts = Counter(checks[i].verdict for i in ids if i in checks)
    whys = sorted({checks[i].why for i in ids if i in checks and checks[i].why})
    ax.set_title(f"{ids[0]} ({len(ids)}): {dict(verdicts)}\n{'; '.join(whys)[:110]}", fontsize=7)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])


def main(argv: list[str]) -> None:
    if len(argv) < 2:
        sys.exit(__doc__)
    out_dir, region_id, opts = Path(argv[0]), argv[1], argv[2:]
    arg = lambda name, default: opts[opts.index(name) + 1] if name in opts else default  # noqa: E731
    verdicts = arg("--verdicts", ",".join(BAD)).split(",")
    per_page = int(arg("--per-page", "12"))
    pc, checks, polys, owned = judged(region_id)
    if "--ids" in opts:
        ids = [int(x) for x in arg("--ids", "").split(",") if x]
        missing = [i for i in ids if i not in polys]
        if missing:
            print(f"not building outlines in {region_id}: {missing}")
        ids = [i for i in ids if i in polys]
    else:
        ids = [i for i in polys if i in owned and i in checks and checks[i].verdict in verdicts]
    if not ids:
        sys.exit(f"{region_id}: nothing to draw")
    groups = panels(ids, polys)
    out_dir.mkdir(parents=True, exist_ok=True)
    cols = min(4, per_page)
    for page in range(0, len(groups), per_page):
        chunk = groups[page:page + per_page]
        rows = -(-len(chunk) // cols)
        fig, axes = plt.subplots(rows, cols, figsize=(4 * cols, 4 * rows), squeeze=False)
        for ax in axes.ravel():
            ax.axis("off")
        for ax, g in zip(axes.ravel(), chunk):
            ax.axis("on")
            draw(ax, g, pc, checks, polys)
        fig.tight_layout()
        path = out_dir / f"{region_id}_{page // per_page}.png"
        fig.savefig(path, dpi=70)
        plt.close(fig)
        print(path)
    print(f"{region_id}: {len(ids)} outlines in {len(groups)} panels; "
          f"{dict(Counter(checks[i].verdict for i in ids if i in checks))}")


if __name__ == "__main__":
    main(sys.argv[1:])
