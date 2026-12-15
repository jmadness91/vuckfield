"""Write test_ground.py without #159 D159.2's test and its `streets` import (the #171 commit's version) to <out>.
    python -I split_test.py <test_ground.py> <out>"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in src else "\n"
text = src.replace("\r\n", "\n")
imp_new = "from vuckfield import build, ground, meshes, photos, streets, surround, textures, world\n"
imp_old = "from vuckfield import build, ground, meshes, photos, surround, textures, world\n"
assert text.count(imp_new) == 1
text = text.replace(imp_new, imp_old)
start = text.index("def test_no_grass_on_what_is_drawn_and_grass_on_a_band_the_ground_is_only_shaped_for():")
end = text.index("def test_two_regions_grow_the_same_grass_on_their_seam_and_none_by_a_road_across_it():")
text = text[:start] + text[end:]
assert "_grass_bare" not in text and "streets." not in text.split("def test_", 1)[0]
Path(sys.argv[2]).write_bytes(text.replace("\n", nl).encode("utf-8"))
print("ok", len(src), "->", len(text))
