"""Compare measure2.py's per-building measures, base against new, over regions.

usage: python -I compare2.py <dir with <region>.base.json and <region>.new.json> [<out.json>]
Prints, per region and in all: front doors (drawn, moved and by how much, lost, gained), sills buried (ground across the
door over its sill), windows (whole, partial, partial below the floor, cells under a door), facade area below v = 0
(non-clad), clad area below the first floor, and joints between wall pieces (texture scale or offset differing).
"""
import json
import math
import sys
from pathlib import Path

TOL_SCALE = 0.01   # 1 %: brick size differs across a joint
TOL_OFF_M = 0.01   # 1 cm: courses (v) or bays (u) offset across a joint


def joint_stats(recs):
    n = scale = off_v = off_u = cop = 0
    worst = (0.0, None)
    for r in recs:
        for j in r["joints"]:
            n += 1
            cop += j["coplanar"]
            rb = max(j["bay"]) / min(j["bay"]) - 1
            rs = max(j["storey"]) / min(j["storey"]) - 1
            if rb > TOL_SCALE or rs > TOL_SCALE:
                scale += 1
                if max(rb, rs) > worst[0]:
                    worst = (max(rb, rs), r["id"])
            off_v += j["dv"] > TOL_OFF_M
            off_u += j["du"] > TOL_OFF_M
    return {"joints": n, "coplanar": cop, "scale_differs": scale, "v_offset": off_v, "u_offset_coplanar": off_u,
            "worst_scale": worst}


def summary(recs):
    doors = [r for r in recs if r["door"]]
    buried = [r["door"]["buried"] for r in doors]
    return {
        "buildings": len(recs),
        "doors": len(doors),
        "sills_buried_1cm": sum(b > 0.01 for b in buried),
        "sills_buried_5cm": sum(b > 0.05 for b in buried),
        "sill_buried_max": round(max(buried, default=0.0), 3),
        "win_whole": sum(r["win_whole"] for r in recs),
        "win_partial": sum(r["win_partial"] for r in recs),
        "win_partial_below_floor": sum(r["win_partial_below"] for r in recs),
        "door_cells": sum(r["door_cells"] for r in recs),
        "below_v0_m2": round(sum(r["below_v0"] for r in recs), 1),
        "clad_below_m2": round(sum(r["clad_below"] for r in recs), 1),
        **joint_stats(recs),
    }


def main():
    d = Path(sys.argv[1])
    regions = sorted(p.name[:-len(".base.json")] for p in d.glob("*.base.json") if (d / p.name.replace(".base.", ".new.")).exists())
    total = {"base": [], "new": []}
    moves_all, rows = [], {}
    for reg in regions:
        b = json.load(open(d / f"{reg}.base.json"))["buildings"]
        n = json.load(open(d / f"{reg}.new.json"))["buildings"]
        total["base"] += b
        total["new"] += n
        bi, ni = {r["id"]: r for r in b}, {r["id"]: r for r in n}
        moved, lost, gained, winchg = [], [], [], 0
        for wid in bi.keys() & ni.keys():
            x, y = bi[wid], ni[wid]
            if x["win_whole"] != y["win_whole"]:
                winchg += 1
            if x["door"] and y["door"]:
                dist = math.hypot(x["door"]["x"] - y["door"]["x"], x["door"]["y"] - y["door"]["y"])
                dsill = y["door"]["sill"] - x["door"]["sill"]
                moved.append((dist, dsill, wid, reg, round(y["door"]["x"], 1), round(y["door"]["y"], 1),
                              round(x["door"]["x"], 1), round(x["door"]["y"], 1)))
            elif x["door"]:
                lost.append((wid, reg, round(x["door"]["x"], 1), round(x["door"]["y"], 1)))
            elif y["door"]:
                gained.append((wid, reg, round(y["door"]["x"], 1), round(y["door"]["y"], 1)))
        moves_all += moved
        sb, sn = summary(b), summary(n)
        rows[reg] = {"base": sb, "new": sn, "doors_lost": lost, "doors_gained": gained,
                     "buildings_windows_changed": winchg,
                     "moved": {"n": len(moved), ">0.01": sum(m[0] > 0.01 for m in moved),
                               ">0.5": sum(m[0] > 0.5 for m in moved), ">1.0": sum(m[0] > 1.0 for m in moved),
                               ">1.5": sum(m[0] > 1.5 for m in moved), "max": round(max((m[0] for m in moved), default=0), 2),
                               "sill_changed_1cm": sum(abs(m[1]) > 0.01 for m in moved),
                               "sill_dmax": round(max((abs(m[1]) for m in moved), default=0), 3)}}
        print(f"== {reg}")
        for k in sb:
            if sb[k] != sn[k]:
                print(f"  {k:26s} {sb[k]!s:>22s} -> {sn[k]!s}")
        print(f"  doors moved {rows[reg]['moved']}, lost {len(lost)}, gained {len(gained)}, "
              f"buildings whose whole windows changed {winchg}")
    sb, sn = summary(total["base"]), summary(total["new"])
    print("== all")
    for k in sb:
        print(f"  {k:26s} {sb[k]!s:>22s} -> {sn[k]!s}")
    moves_all.sort(reverse=True)
    dist = [m[0] for m in moves_all]
    print(f"  doors matched {len(dist)}: moved >1 cm {sum(x > 0.01 for x in dist)}, >0.5 m {sum(x > 0.5 for x in dist)},"
          f" >1 m {sum(x > 1 for x in dist)}, >1.5 m {sum(x > 1.5 for x in dist)}, >2 m {sum(x > 2 for x in dist)},"
          f" max {dist[0] if dist else 0:.2f} m; median of those moved "
          f"{sorted(x for x in dist if x > 0.01)[len([x for x in dist if x > 0.01]) // 2] if any(x > 0.01 for x in dist) else 0:.2f}")
    print("  sills changed >1 cm:", sum(abs(m[1]) > 0.01 for m in moves_all),
          "max", round(max((abs(m[1]) for m in moves_all), default=0), 3))
    print("  largest moves (m, sill change m, way, region, new E N, old E N):")
    for m in moves_all[:12]:
        print("   ", tuple(round(v, 2) if isinstance(v, float) else v for v in m))
    if len(sys.argv) > 2:
        json.dump({"regions": rows, "all": {"base": sb, "new": sn}, "moves": moves_all}, open(sys.argv[2], "w"))


if __name__ == "__main__":
    main()
