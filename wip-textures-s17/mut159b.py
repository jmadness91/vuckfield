"""#159 after review rv159b: mut159's mutants plus the reviewer's that survived (R1, R3, R4, R5) and its others."""
import runpy
from pathlib import Path

_base = runpy.run_path(str(Path(__file__).with_name("mut159.py")))
TESTS = _base["TESTS"]
G, M = "vuckfield/ground.py", "vuckfield/meshes.py"
CALL = "grass = ground.grass(bng[:, 0], bng[:, 1], drawn, surface.spacing)"
MUTANTS = list(_base["MUTANTS"]) + [
    ("R1 candidates within 1.3 cells (short of the hexagon's far corners, 1.41)", G,
     "cell_m * math.sqrt(2) * (1 + 1e-9)", "cell_m * 1.3"),
    ("R1b candidates within 2.6 m", G, "cell_m * math.sqrt(2) * (1 + 1e-9)", "2.6"),
    ("R2 a diamond, not the six triangles", G,
     "AROUND = ((1, 0), (1, 1), (0, 1), (-1, 0), (-1, -1), (0, -1))", "AROUND = ((1, 0), (0, 1), (-1, 0), (0, -1))"),
    ("R3 overlaps, not intersects (a vertex wholly under a road keeps its grass)", G,
     "out[k[shapely.intersects(drawn, hexes)]] = 0.0", "out[k[shapely.overlaps(drawn, hexes)]] = 0.0"),
    ("R4 the apron's vertices take no bare rule", M, CALL,
     "grass = np.where(np.arange(len(bng))[:, None] < rows * cols, ground.grass(bng[:, 0], bng[:, 1], drawn, "
     "surface.spacing), ground.grass(bng[:, 0], bng[:, 1]))"),
    ("R5 what is drawn cut at the region's own box", M, CALL,
     "grass = ground.grass(bng[:, 0], bng[:, 1], None if drawn is None else drawn.intersection(box(region.min_e, "
     "region.min_n, region.max_e, region.max_n)), surface.spacing)"),
    ("R6 a half-size hexagon", G, "+ np.array(AROUND) * cell_m)", "+ np.array(AROUND) * cell_m / 2)"),
    ("R7 a floor of 0.001 (never quite none)", G, "return np.clip(out, 0, 1).astype(np.float32)",
     "return np.clip(out, 0.001, 1).astype(np.float32)"),
]
