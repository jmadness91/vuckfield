# Textures s10: the re-check's X4 (the turn rounded to 0.1, not 1e-9) against the rim_starts test with a 2 degree
# runner-up first by x.
TESTS = ["tests/test_textures.py", "-k", "rim_starts"]
MUTANTS = [
    ("X4 turn rounded to 0.1", "vuckfield/textures.py",
     "    turn = np.round((d_in[idx] * d_out[idx]).sum(axis=1), 9)",
     "    turn = np.round((d_in[idx] * d_out[idx]).sum(axis=1), 1)"),
]
