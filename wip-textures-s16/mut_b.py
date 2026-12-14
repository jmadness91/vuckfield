"""#156 step 3 mutants, part B: the material (meshes.py), the UVs (water.py), the seam test's reach."""
TESTS = ["tests/test_water.py", "tests/test_textures.py"]
M, W = "vuckfield/meshes.py", "vuckfield/water.py"
MUTANTS = [
    ("B1 colour white", M, "name=f\"M_{name}\", baseColorFactor=COLOURS[name], normalTexture=textures.maps(name)[1]",
     "name=f\"M_{name}\", baseColorFactor=(1.0, 1.0, 1.0, 1.0), normalTexture=textures.maps(name)[1]"),
    ("B2 no normal map", M, "normalTexture=textures.maps(name)[1], metallicFactor=0.0,",
     "normalTexture=None, metallicFactor=0.0,"),
    ("B3 rough 0.9", M, "            roughnessFactor=textures.SPECS[name].roughness)\n    if name in textures.SPECS:",
     "            roughnessFactor=0.9)\n    if name in textures.SPECS:"),
    ("B4 metal", M, "normalTexture=textures.maps(name)[1], metallicFactor=0.0,",
     "normalTexture=textures.maps(name)[1], metallicFactor=1.0,"),
    ("B5 old branch first", M, "    if name in textures.NORMAL_ONLY:  # water", "    if False:  # water"),
    ("B6 region phase", W, 'np.asarray(e, float) - o["e"]', "np.asarray(e, float) - region.origin_e"),
    ("B7 v north", W, 'o["n"] - np.asarray(n, float)', 'np.asarray(n, float) - o["n"]'),
    ("B8 no-world origin 0", W, 'else {"e": region.origin_e, "n": region.origin_n})', 'else {"e": 0.0, "n": 0.0})'),
    ("B9 the old UVs", W, "uv_m=uv_m(v2[:, 0], v2[:, 1], region),", "uv_m=np.column_stack([x, y]),"),
    ("B10 BNG phase", W, "    return np.column_stack([np.asarray(e, float) - o[\"e\"], o[\"n\"] - np.asarray(n, float)])",
     "    return np.column_stack([np.asarray(e, float), -np.asarray(n, float)])"),
    ("B11 compact skips water", "vuckfield/textures.py",
     'if name not in SPECS or name in ALPHA or name.startswith(("facade_", "shopfront_", "door_"))',
     'if name not in SPECS or name in ALPHA or name in NORMAL_ONLY or name.startswith(("facade_", "shopfront_", "door_"))'),
]
