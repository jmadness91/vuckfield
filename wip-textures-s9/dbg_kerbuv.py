"""Run one pytest node with textures.kerb_uv and rim_starts wrapped: on kerb_uv's failure, print the unvisited
edges, their vertices and what rim_starts saw.

usage: python -I dbg_kerbuv.py <pipeline dir> <pytest node>"""
import os
import sys

os.chdir(sys.argv[1])
sys.path.insert(0, sys.argv[1])
import numpy as np  # noqa: E402
import pytest  # noqa: E402

from vuckfield import textures  # noqa: E402

orig_uv, orig_starts = textures.kerb_uv, textures.rim_starts
last = {}


def starts(rim, xy, split=None):
    out = orig_starts(rim, xy, split)
    last.update(rim=np.asarray(rim), xy=np.asarray(xy), split=None if split is None else np.asarray(split).copy(),
                out=out)
    return out


def uv(rim, upper, lower):
    try:
        return orig_uv(rim, upper, lower)
    except ValueError:
        rim = np.asarray(rim)
        k = len(upper)
        ends = np.zeros(k, bool)
        ends[rim[:, 1]] = True
        starts_ = ~ends[rim[:, 0]]
        print("rim edges", len(rim), "chain starts", starts_.sum())
        nxt = np.full(k, -1)
        nxt[rim[:, 0]] = np.arange(len(rim))
        seen = np.zeros(len(rim), bool)
        for s in np.nonzero(starts_)[0]:
            e = s
            while e >= 0 and not seen[e]:
                seen[e] = True
                e = nxt[rim[e, 1]]
        for e in np.nonzero(~seen)[0]:
            print("unvisited", e, rim[e], upper[rim[e, 0]], upper[rim[e, 1]])
        r0 = last["rim"]
        print("rim_starts saw", len(r0), "edges; marked", last["out"].sum(), "; split", last["split"].sum())
        # the top-vertex rim edges whose ends coincide with the unvisited skirt vertices
        for e in np.nonzero(~seen)[0]:
            for p in (upper[rim[e, 0]], upper[rim[e, 1]]):
                hit = np.nonzero(np.all(np.abs(last["xy"] - p) < 1e-9, axis=1))[0]
                for h in hit:
                    ins = np.nonzero(r0[:, 1] == h)[0]
                    outs = np.nonzero(r0[:, 0] == h)[0]
                    print("  top vertex", h, "in", ins, "out", outs, "split", last["split"][h], "start", last["out"][h])
        raise


textures.kerb_uv, textures.rim_starts = uv, starts
sys.exit(pytest.main(["-q", "-x", "-p", "no:cacheprovider", sys.argv[2]]))
