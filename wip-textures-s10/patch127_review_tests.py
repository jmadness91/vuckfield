"""#127 step 2 review (notes 1, 2, 4): tests that name the chosen values, the kerb's tones, arris and joints, where u
restarts on surface_mesh's rims, and the glb's wraps. Exact text, once each.

usage: python -I patch127_review_tests.py <pipeline/tests/test_textures.py>"""
import sys
from pathlib import Path

GLB_TEST = '''

def test_the_glb_clamps_an_axis_that_never_leaves_one_tile_and_mirrors_v_as_before():
    """#127 step 2 (review note 4): each texture takes its material's wrap (glb.wrap). The kerb's v and the ridge
    caps' v (textures.ONE_TILE) are clamped, so a filter or a mip never blends the kerb's top with its deepest row;
    the platform edge's u likewise; a MIRROR_V facade mirrors v; the rest repeat, with no sampler (glTF's default)."""
    assert glb.wrap("kerb") == (glb.REPEAT, glb.CLAMP_TO_EDGE)
    assert glb.wrap("roof_ridge_clay") == (glb.REPEAT, glb.CLAMP_TO_EDGE)
    assert glb.wrap("platform_edge") == (glb.CLAMP_TO_EDGE, glb.REPEAT)
    assert glb.wrap("platform_wall") == (glb.REPEAT, glb.CLAMP_TO_EDGE)
    assert glb.wrap("facade_tile_hung") == (glb.REPEAT, glb.MIRRORED_REPEAT)
    assert glb.wrap("paving") == glb.wrap("tarmac") == (glb.REPEAT, glb.REPEAT)
    names = ["kerb", "paving", "facade_tile_hung", "roof_ridge_slate", "platform_edge"]
    parts = [meshes._finish(trimesh.creation.box(), n, uv_m=np.zeros((8, 2))) for n in names]
    doc = _doc(glb.name_images(trimesh.Scene(parts).export(file_type="glb")))
    tex, samplers = doc["textures"], doc["samplers"]
    for m in doc["materials"]:
        x = m["name"][2:]
        refs = [m["pbrMetallicRoughness"].get("baseColorTexture"), m.get("normalTexture"),
                m["pbrMetallicRoughness"].get("metallicRoughnessTexture")]
        for ref in filter(None, refs):
            t = tex[ref["index"]]
            got = (glb.REPEAT, glb.REPEAT) if "sampler" not in t else \\
                (samplers[t["sampler"]]["wrapS"], samplers[t["sampler"]]["wrapT"])
            assert got == glb.wrap(x), (x, t["name"])
    assert len(samplers) == len({(s["wrapS"], s["wrapT"]) for s in samplers}) == 3  # one each, none a default
'''

NAMED_TEST = '''

def test_the_pavings_sets_colours_and_kerb_are_the_ones_chosen():
    """#127 step 2 (D127.3), named here (review note 1: a test that reads a constant cannot catch a change to it): the
    pinned set each piece is drawn from, at what mean and wear; the flags' scale and colour; the kerb's units, depth
    and face, its foot at the road's level (streets' kerb height over the carriageway)."""
    from vuckfield import streets
    assert textures.PAVED == ("footway", "paving", "path") == streets.SURFACES
    assert {n: photos.KINDS[n].set_id for n in textures.PAVED} == {
        "footway": "ambientcg-Asphalt031", "paving": "polyhaven-concrete_pavement_02",
        "path": "polyhaven-gravel_ground_01"}
    assert (photos.FOOTWAY_MEAN, photos.PAVING_MEAN, photos.PATH_MEAN) == ((92, 92, 90), (150, 146, 138), (126, 110, 84))
    assert min(photos.FOOTWAY_MEAN) > max(photos.TARMAC_MEAN)  # a footway a little lighter than the road
    assert textures.FOOTWAY_VARY == 0.12 < textures.TARMAC_VARY
    k = photos.KINDS["paving"]
    assert (k.size_m, k.paint, k.ao, k.flatten_m) == ((2.7, 2.7), 0.5, 0.6, 0.15)  # 450 mm flags, 6 x 6 a tile
    assert {n: (photos.KINDS[n].size_m, photos.KINDS[n].flatten_m) for n in ("footway", "path")} == {
        "footway": ((1.0, 1.0), 0.1), "path": ((3.0, 3.0), 0.08)}
    assert (textures.KERB_UNIT_M, textures.KERB_UNITS, textures.KERB_V_M) == (0.915, 4, 0.3)  # BS 7263's 915 mm
    assert textures.KERB_FACE_M == pytest.approx(streets.KERB_M)
'''

SUBS = [
    # glb wraps, after the glb's photographic maps test (before the next top-level def after _doc's users)
    ("\n\ndef test_each_paved_piece_has_a_material_drawn_at_its_photographs_scale(monkeypatch):\n",
     GLB_TEST + NAMED_TEST + "\n\ndef test_each_paved_piece_has_a_material_drawn_at_its_photographs_scale(monkeypatch):\n"),
    # CI: the procedural flags are 450 mm (6 a tile), the kerb's shading painted in, the means held closely
    ("        means = {n: np.asarray(textures.image(n), float).reshape(-1, 3).mean(axis=0) for n in (\"footway\", \"path\")}\n"
     "        kerb = np.asarray(textures.image(\"kerb\"), float)\n",
     "        means = {n: np.asarray(textures.image(n), float).reshape(-1, 3).mean(axis=0) for n in (\"footway\", \"path\")}\n"
     "        kerb = np.asarray(textures.image(\"kerb\"), float)\n"
     "        flags = np.asarray(textures.image(\"paving\"), float).mean(axis=2)\n"),
    ("    assert np.allclose(means[\"footway\"], photos.FOOTWAY_MEAN, atol=1.0)\n"
     "    assert np.allclose(means[\"path\"], photos.PATH_MEAN, atol=1.0)\n"
     "    assert kerb.shape[1] == 16 * kerb.shape[0]  # 3.66 m by 0.3 m: its joints a few pixels wide\n",
     "    assert np.allclose(means[\"footway\"], photos.FOOTWAY_MEAN, atol=0.25)\n"
     "    assert np.allclose(means[\"path\"], photos.PATH_MEAN, atol=0.25)\n"
     "    assert kerb.shape[1] == 16 * kerb.shape[0]  # 3.66 m by 0.3 m: its joints a few pixels wide\n"
     "    joints = flags.mean(axis=0) < 0.85 * np.median(flags.mean(axis=0))  # dark columns: the joints across u\n"
     "    assert (joints & ~np.roll(joints, 1)).sum() == 6  # 450 mm flags, 6 a 2.7 m tile, procedural too\n"
     "    top, face = kerb[-max(2, kerb.shape[0] // 40):].mean(), kerb[kerb.shape[0] // 2].mean()\n"
     "    assert abs(top - face) > 4  # the arris shaded into the colour (no normal map without the sets)\n"),
    # the kerb: each unit its own tone, the arris pale, the joints in the normal map
    ("    assert max(tones) - min(tones) > 4  # each unit its own\n",
     "    assert max(tones) - min(tones) > 8  # each unit its own (+-4.5 %, against +-1 % of speckle)\n"),
    ("    assert abs(green[face][:, ~dark].mean()) < 0.02\n",
     "    assert abs(green[face][:, ~dark].mean()) < 0.02\n"
     "    arris = d < 0.6 * textures.KERB_ARRIS_M\n"
     "    assert luma[arris][:, ~dark].mean() > 1.03 * luma[face][:, ~dark].mean()  # worn pale\n"
     "    red = nrm[..., 0] - 0.5  # + leans along u\n"
     "    edges = dark ^ np.roll(dark, 1)  # a joint's two sides: its walls lean in\n"
     "    assert np.abs(red[face][:, edges]).mean() > 10 * np.abs(red[face][:, ~dark & ~edges]).mean()\n"),
]
p = Path(sys.argv[1])
raw = p.read_bytes()
crlf = b"\r\n" in raw
t = raw.decode("utf-8").replace("\r\n", "\n")
bad = 0
for old, new in SUBS:
    if t.count(old) != 1:
        print(f"found {t.count(old)}: {old.splitlines()[0][:90] if old.strip() else repr(old[:60])}")
        bad += 1
        continue
    t = t.replace(old, new)
p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("done" if not bad else f"{bad} not applied")
raise SystemExit(1 if bad else 0)
