"""#127 step 2: test_textures' kerb-UV check as a helper, run on surface_mesh's rims (as before) and on paved_meshes'
skirts as the tables draw them (kerb units on a footway's and the flags' rims, earth on a path's), plus the tables.

usage: python -I patch127_kerbtest.py <pipeline/tests/test_textures.py>"""
import sys
from pathlib import Path

OLD = '''    for geom in (ring, spike, edge):
        mesh = streets.surface_mesh(geom, r, surface, streets.LIFT_PAVED_M, "paving")
        uv = np.asarray(mesh.visual.uv) * textures.FLAT["paving"]  # back to metres
        v3 = np.asarray(mesh.vertices)  # glTF y-up
        side = np.abs(mesh.face_normals[:, 1]) < 0.1
        assert side.sum() > 20
        f = mesh.faces[side]
        xz = np.round(v3[:, [0, 2]], 5)
        _, place = np.unique(xz, axis=0, return_inverse=True)
        place = place.ravel()
        top_y = np.full(place.max() + 1, -np.inf)
        np.maximum.at(top_y, place[f.ravel()], v3[f.ravel(), 1])  # the top over each place, among the skirt's
        for i, j in ((0, 1), (1, 2), (0, 2)):
            a, b = f[:, i], f[:, j]
            same = place[a] == place[b]
            run = np.sqrt(((v3[a][:, [0, 2]] - v3[b][:, [0, 2]]) ** 2).sum(axis=1)
                          + (top_y[place[a]] - top_y[place[b]]) ** 2)
            du = np.abs(uv[a, 0] - uv[b, 0])
            assert np.allclose(du[same], 0, atol=1e-6)
            assert np.allclose(du[~same], run[~same], atol=1e-4), (du[~same] - run[~same]).max()
        corners = np.unique(f.ravel())
        assert np.allclose(uv[corners, 1], top_y[place[corners]] - v3[corners, 1], atol=1e-6)
'''
NEW = '''    for geom in (ring, spike, edge):
        mesh = streets.surface_mesh(geom, r, surface, streets.LIFT_PAVED_M, "paving")
        _assert_skirt_uv_runs_along_its_top(mesh, "paving")


def _assert_skirt_uv_runs_along_its_top(mesh, material: str, at_least: int = 20) -> None:
    """Within every skirt triangle of `mesh` (drawn in `material`, its UVs metres / its tile) u changes by the length
    of the top between its corners and no more, and v is how far each corner lies under the top above it (to
    textures.KERB_V_M: a deeper skirt's foot is the kerb tile's last row)."""
    uv = np.asarray(mesh.visual.uv) * np.asarray(meshes._tile(material), float)  # back to metres
    v3 = np.asarray(mesh.vertices)  # glTF y-up
    side = np.abs(mesh.face_normals[:, 1]) < 0.1
    assert side.sum() > at_least, material
    f = mesh.faces[side]
    xz = np.round(v3[:, [0, 2]], 5)
    _, place = np.unique(xz, axis=0, return_inverse=True)
    place = place.ravel()
    top_y = np.full(place.max() + 1, -np.inf)
    np.maximum.at(top_y, place[f.ravel()], v3[f.ravel(), 1])  # the top over each place, among the skirt's
    for i, j in ((0, 1), (1, 2), (0, 2)):
        a, b = f[:, i], f[:, j]
        same = place[a] == place[b]
        run = np.sqrt(((v3[a][:, [0, 2]] - v3[b][:, [0, 2]]) ** 2).sum(axis=1)
                      + (top_y[place[a]] - top_y[place[b]]) ** 2)
        du = np.abs(uv[a, 0] - uv[b, 0])
        assert np.allclose(du[same], 0, atol=1e-6), material
        assert np.allclose(du[~same], run[~same], atol=1e-4), (material, (du[~same] - run[~same]).max())
    corners = np.unique(f.ravel())
    depth = np.minimum(top_y[place[corners]] - v3[corners, 1], textures.KERB_V_M * (1 - 1e-3))
    assert np.allclose(uv[corners, 1], depth, atol=1e-6), material


def test_the_paving_is_drawn_in_its_pieces_materials_with_kerbs_on_the_footways_and_flags_and_earth_on_paths():
    """#127 step 2, the tables town's paved_meshes draws by (streets.PAVED_MATERIALS, SKIRT_MATERIALS): each piece's top
    in its own material; a footway's and the flags' skirts precast kerb units on a carriageway's edge and at the
    pavement's back alike, a path's its own earth both sides; a footbridge's deck the footway's asphalt as its
    approaches. On a street with a shop, flags, gravel and country paths (town's test of the pieces): every skirt's
    u runs along its top in each material it is drawn in."""
    from test_streets import _every_kind, _west_town, bumpy_surface, region

    from vuckfield import streets
    assert streets.PAVED_MATERIALS == {"footway": "footway", "paving": "paving", "path": "path"}
    assert streets.SKIRT_MATERIALS == {("kerb", "footway"): "kerb", ("kerb", "paving"): "kerb", ("kerb", "path"): "path",
                                       ("edge", "footway"): "kerb", ("edge", "paving"): "kerb", ("edge", "path"): "path"}
    assert meshes.ROAD_MATERIAL["footway"] == "footway"
    r, surface = region(), bumpy_surface()
    plan = _every_kind(_west_town)
    ms = {m.visual.material.name[2:]: m for m in streets.paved_meshes(plan, r, surface)}
    assert set(ms) == {"footway", "paving", "path", "kerb"}
    for name in ("footway", "paving"):  # tops only: their skirts are the kerb's
        assert (ms[name].face_normals[:, 1] > 0.5).all(), name
    assert (np.abs(ms["kerb"].face_normals[:, 1]) < 0.1).all()
    for name in ("kerb", "path"):
        _assert_skirt_uv_runs_along_its_top(ms[name], name, at_least=4)
'''
p = Path(sys.argv[1])
raw = p.read_bytes()
crlf = b"\r\n" in raw
t = raw.decode("utf-8").replace("\r\n", "\n")
if t.count(OLD) != 1:
    raise SystemExit(f"found {t.count(OLD)}")
t = t.replace(OLD, NEW)
p.write_bytes(t.replace("\n", "\r\n").encode() if crlf else t.encode())
print("done")
