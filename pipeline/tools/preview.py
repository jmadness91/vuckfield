"""Render a plan-view PNG of a built region (sanity check without Unreal).

Usage: python tools/preview.py nursery-lane [out.png]
"""
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import trimesh  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def load(path):
    scene = trimesh.load(path, force="scene")
    return [g.copy().apply_transform(scene.graph.get(n)[0]) for n in scene.graph.nodes_geometry
            for g in [scene.geometry[scene.graph[n][1]]]]


def main():
    region = sys.argv[1]
    d = ROOT / "build" / "regions" / region
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else d / "preview.png"
    manifest = json.loads((d / "manifest.json").read_text())
    fig, ax = plt.subplots(figsize=(8, 12), dpi=110)
    t = load(d / "terrain.glb")[0]
    ext = manifest["coordinates"]["extent_local_m"]
    v = t.vertices  # glTF: x east, y up, z south
    v = v[(v[:, 0] >= ext["x_east"][0]) & (v[:, 0] <= ext["x_east"][1]) &  # the grid, not the apron past the edge
          (-v[:, 2] >= ext["y_north"][0]) & (-v[:, 2] <= ext["y_north"][1])]
    sc = ax.tricontourf(v[:, 0], -v[:, 2], v[:, 1], levels=30, cmap="terrain")
    fig.colorbar(sc, ax=ax, shrink=0.5, label="height m (OD)")
    style = {"roads": ("#333", 1.0), "rail": ("#8a6d55", 1.0), "buildings": ("#d9cbb6", 1.0)}
    for name, (colour, alpha) in style.items():
        if not (d / f"{name}.glb").exists():  # rail: only regions with a railway
            continue
        for m in load(d / f"{name}.glb"):
            tri = m.vertices[m.faces][:, :, [0, 2]] * [1, -1]
            ax.add_collection(matplotlib.collections.PolyCollection(tri, facecolors=colour, edgecolors="none", alpha=alpha))
    if "trees" in manifest:
        rows = json.loads((d / manifest["trees"]["file"]).read_text())["trees"]
        ax.add_collection(matplotlib.collections.PatchCollection(
            [matplotlib.patches.Circle((x / 100, -y / 100), r) for x, y, _, _, r, _, _ in rows],
            facecolor="#2e6b2e", edgecolor="none", alpha=0.55))
    for lm in manifest["landmarks"]:
        for m in load(d / lm["file"]):
            tri = m.vertices[m.faces][:, :, [0, 2]] * [1, -1]
            ax.add_collection(matplotlib.collections.PolyCollection(tri, facecolors="#c0301e", edgecolors="#c0301e"))
        p = lm["local_m"]
        ax.annotate(lm["name"], (p["x_east"], p["y_north"]), xytext=(8, 8), textcoords="offset points",
                    fontsize=9, weight="bold", bbox=dict(boxstyle="round", fc="white", alpha=0.8))
    for vp in manifest.get("viewpoints", []):
        x, y = vp["location_cm"][0] / 100, -vp["location_cm"][1] / 100
        yaw = np.radians(vp["rotation_deg"]["yaw"])  # Unreal yaw: +X east, +Y south
        ax.annotate("", xy=(x + 45 * np.cos(yaw), y - 45 * np.sin(yaw)), xytext=(x, y),
                    arrowprops=dict(arrowstyle="->", color="#1f4fd1", lw=2))
        ax.plot([x], [y], "o", color="#1f4fd1", ms=5)
        ax.annotate(vp["id"], (x, y), xytext=(-6, -12), textcoords="offset points", fontsize=8, color="#1f4fd1")
    ax.set_aspect("equal")
    ax.set_title(f"{manifest['name']} - plan view (north up, metres from origin)")
    fig.tight_layout()
    fig.savefig(out)
    print(out)


if __name__ == "__main__":
    main()
