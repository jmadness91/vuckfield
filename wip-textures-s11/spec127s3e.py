# Textures s11, #127 step 3: the reviewer's note A (N2, N3): paved_meshes passes sliver_free's limits to flags.lay,
# against test_streets.py's whole file (no photo tests in it).
TESTS = ["tests/test_streets.py"]
ST = "vuckfield/streets.py"
CALL = "flags.lay(tv[:, :2] + origin, tf, to_lay, chains, MIN_EDGE_M, MIN_WIDTH_M)"
MUTANTS = [
    ("N2 no width passed", ST, CALL, "flags.lay(tv[:, :2] + origin, tf, to_lay, chains, MIN_EDGE_M)"),
    ("N3 a 1 mm edge passed", ST, CALL, "flags.lay(tv[:, :2] + origin, tf, to_lay, chains, 1e-3, MIN_WIDTH_M)"),
    ("N3b the limits swapped", ST, CALL, "flags.lay(tv[:, :2] + origin, tf, to_lay, chains, MIN_WIDTH_M, MIN_EDGE_M)"),
    ("N3c width by name only", ST, CALL, "flags.lay(tv[:, :2] + origin, tf, to_lay, chains, min_width=MIN_WIDTH_M)"),
]
