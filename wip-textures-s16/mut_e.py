"""#156 step 3 mutants after review rv156s3: v as stored, the tile under the fake unreal, doubleSided."""
TESTS = ["tests/test_water.py", "tests/test_textures.py"]
W, M = "vuckfield/water.py", "vuckfield/meshes.py"
MUTANTS = [
    ("E1 v south before export", W, 'np.asarray(n, float) - o["n"]])', 'o["n"] - np.asarray(n, float)])'),
    ("E2 u in BNG phase", W, 'np.column_stack([np.asarray(e, float) - o["e"],', "np.column_stack([np.asarray(e, float),"),
    ("E3 two-sided water", M, "            roughnessFactor=textures.SPECS[name].roughness)\n    if name in textures.SPECS:",
     "            roughnessFactor=textures.SPECS[name].roughness, doubleSided=True)\n    if name in textures.SPECS:"),
    ("E4 unreal TileM 2 m", "unreal/Content/Python/vuckfield_ue/water.py", "TILE: 4.0", "TILE: 2.0"),
    ("E5 the old UVs", W, "uv_m=uv_m(v2[:, 0], v2[:, 1]),", "uv_m=np.column_stack([x, y]),"),
    ("E6 v from region north", W, 'np.asarray(n, float) - o["n"]])', 'np.asarray(n, float) - 50.0])'),
]
