"""#159 mutants: the grass channel (ground.Grass, terrain_mesh, glb's TEXCOORD_1)."""
TESTS = ["tests/test_ground.py", "tests/test_glb.py"]
G, M, B = "vuckfield/ground.py", "vuckfield/meshes.py", "vuckfield/glb.py"
MUTANTS = [
    ("G1 a lawn grown long", G, 'GRASS = {"lawn": (1.0, 0.15),', 'GRASS = {"lawn": (1.0, 0.9),'),
    ("G2 no thinning under crowns", G, "out[:, 0] *= 1 - CROWN_THIN *", "out[:, 0] *= 1 - 0.0 *"),
    ("G3 litter thinned again", G, "raw[:, -2] * (1 - raw[:, 1 + PRIORITY.index(\"wood\")])", "raw[:, -2]"),
    ("G4 countryside as the town's lawn", G, "+ raw[:, 4:5] * country", "+ raw[:, 4:5] * np.array(GRASS[\"lawn\"])"),
    ("G5 fields reversed", G, "np.array(PASTURE) * (1 - t) + np.array(GRASS[\"meadow\"]) * t",
     "np.array(PASTURE) * t + np.array(GRASS[\"meadow\"]) * (1 - t)"),
    ("G6 grass under what is drawn", G, "BARE_M)] = 0.0", "BARE_M)] = out[shapely.dwithin(drawn, shapely.points(e, n), BARE_M)]"),
    ("G7 bare only inside", G, "shapely.points(e, n), BARE_M)", "shapely.points(e, n), 0.0)"),
    ("G8 terrain ignores drawn", M, "grass = ground.grass(bng[:, 0], bng[:, 1], drawn)", "grass = ground.grass(bng[:, 0], bng[:, 1])"),
    ("G9 skirt without grass", M, "np.vstack([grass, grass[skirt_of]])", "np.vstack([grass, 0 * grass[skirt_of]])"),
    ("G10 no rename", B, 'ATTRIBUTES = {"_grass": "TEXCOORD_1"}', "ATTRIBUTES = {}"),
    ("G11 the wrong channel", B, 'ATTRIBUTES = {"_grass": "TEXCOORD_1"}', 'ATTRIBUTES = {"_grass": "TEXCOORD_2"}'),
    ("G12 a clash overwritten", B, "                    if new in att:\n", "                    if False:\n"),
    ("G13 length from the lawn alone", G, "out = raw[:, :4] @", "out = raw[:, :1] @ np.ones((1, 4)) @"),
    ("G14 float64 stored", G, "return np.clip(out, 0, 1).astype(np.float32)", "return np.clip(out, 0, 1)"),
]
