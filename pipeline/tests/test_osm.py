from pathlib import Path

import numpy as np
import pytest

from vuckfield import align, meshes, osm
from vuckfield.region import Region, bng_to_lonlat

import regions  # tests/regions.py: real-data tests need locally built regions (D17)

E0, N0 = 547400.0, 121350.0  # town-centre origin, BNG


def node(i, de, dn):
    lon, lat = bng_to_lonlat(E0 + de, N0 + dn)
    return f'<node id="{i}" lat="{lat:.9f}" lon="{lon:.9f}"/>'


def osm_file(tmp_path: Path, outer_way_is_building=False) -> Path:
    """A 40 x 30 m school around a 10 x 10 m courtyard, mapped as a multipolygon relation whose outer
    ring is split across two ways (as real data often is)."""
    nodes = [node(1, 0, 0), node(2, 40, 0), node(3, 40, 30), node(4, 0, 30),
             node(5, 15, 10), node(6, 25, 10), node(7, 25, 20), node(8, 15, 20)]
    building_tag = '<tag k="building" v="yes"/>' if outer_way_is_building else ""
    xml = f"""<?xml version="1.0"?><osm version="0.6">
{''.join(nodes)}
<way id="10"><nd ref="1"/><nd ref="2"/><nd ref="3"/>{building_tag}</way>
<way id="11"><nd ref="3"/><nd ref="4"/><nd ref="1"/></way>
<way id="12"><nd ref="5"/><nd ref="6"/><nd ref="7"/><nd ref="8"/><nd ref="5"/></way>
<relation id="777">
  <member type="way" ref="10" role="outer"/><member type="way" ref="11" role="outer"/>
  <member type="way" ref="12" role="inner"/>
  <tag k="type" v="multipolygon"/><tag k="building" v="school"/><tag k="name" v="Main Building"/>
</relation>
</osm>"""
    p = tmp_path / "map.osm"
    p.write_text(xml)
    return p


def region():
    return Region(id="t", name="t", min_e=E0 - 100, min_n=N0 - 100, max_e=E0 + 100, max_n=N0 + 100,
                  origin_e=E0, origin_n=N0, mesh_spacing_m=2.0)


def test_relation_building_is_read_with_its_courtyard(tmp_path):
    ways = osm.read_ways(osm_file(tmp_path))
    (b,) = osm.buildings(ways, region())
    assert b.id == -777 and b.tags["name"] == "Main Building" and b.replaces == (10, 11)
    poly = b.polygon()
    assert len(poly.interiors) == 1
    assert poly.area == pytest.approx(40 * 30 - 10 * 10, rel=1e-3)


def test_outer_way_tagged_as_building_is_not_drawn_twice(tmp_path):
    ways = osm.read_ways(osm_file(tmp_path, outer_way_is_building=True))
    assert [b.id for b in osm.buildings(ways, region())] == [-777]


def test_relation_with_a_member_outside_the_download_is_skipped(tmp_path):
    p = osm_file(tmp_path)
    p.write_text(p.read_text().replace('<member type="way" ref="12" role="inner"/>',
                                       '<member type="way" ref="12" role="inner"/><member type="way" ref="99" role="inner"/>'))
    assert osm.buildings(osm.read_ways(p), region()) == []


def test_shift_moves_holes_with_the_outline(tmp_path):
    (b,) = osm.buildings(osm.read_ways(osm_file(tmp_path)), region())
    (s,) = align.shift_ways([b], 2.0, -1.0)
    assert s.polygon().interiors[0].bounds == pytest.approx(
        np.add(b.polygon().interiors[0].bounds, [2, -1, 2, -1]).tolist())


class Flat:
    def sample(self, e, n):
        return np.full(np.shape(e), 30.0) if np.ndim(e) else 30.0


def test_courtyard_is_open_with_walls_facing_into_it(tmp_path):
    (b,) = osm.buildings(osm.read_ways(osm_file(tmp_path)), region())
    parts = meshes.building_meshes([b], region(), Flat())
    v = np.vstack([m.vertices for m in parts])
    # Plan area under upward-facing faces (any roof shape; floors face down, walls sideways), the ridge caps on the
    # roof left out (#95: they stand on it, over its own plan area).
    plan = sum((m.area_faces * m.face_normals[:, 1])[m.face_normals[:, 1] > 0.05].sum() for m in parts
               if "ridge" not in m.visual.material.name)
    assert plan == pytest.approx(40 * 30 - 10 * 10, rel=1e-3)  # no roof over the courtyard
    # Courtyard walls (x 15..25, y 10..20 local; glTF z = -north) face inward, toward the courtyard centre.
    walls = np.vstack([np.c_[m.triangles_center, m.face_normals] for m in parts])
    cx, cz = 20.0, -15.0
    inner = walls[(np.abs(walls[:, 4]) < 0.01) & (walls[:, 0] > 14.9) & (walls[:, 0] < 25.1)
                  & (walls[:, 2] < -9.9) & (walls[:, 2] > -20.1)]
    # all four courtyard walls exist (a pitched roof's regions may split them into more triangles)
    sides = {(round(float(nx)), round(float(nz))) for nx, nz in inner[:, [3, 5]]}
    assert sides == {(1, 0), (-1, 0), (0, 1), (0, -1)}
    to_centre = np.c_[cx - inner[:, 0], cz - inner[:, 2]]
    assert (np.einsum("ij,ij->i", inner[:, [3, 5]], to_centre) > 0).all()
    assert v[:, 1].min() == pytest.approx(30.0 - meshes.BUILDING_SINK_M)


@regions.needs("town-centre")
def test_town_centre_includes_its_relation_buildings():
    # Region 2 acceptance: Uckfield College Main Building (r20222542), Grants Hill Court (r20222543) and the
    # school (r6211640) are multipolygon relations; before relations were read, all three were missing.
    import json
    m = json.loads((Path(__file__).resolve().parents[2] / "build" / "regions" / "town-centre" / "manifest.json").read_text())
    assert m["counts"]["buildings_from_relations"] >= 3
