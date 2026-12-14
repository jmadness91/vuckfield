"""#158 preview: a copy of nursery-lane's build with the new crown prototypes (scratch leaf sets), each tree's variant
recomputed from its kind (old variant >= 3: conifer), radius and height, and the manifest's trees entry to match.

    python -I prev158.py <worktree build/> <out build/> <scratch sets dir>
"""
import json
import shutil
import sys
from pathlib import Path

src, out, sets = (Path(a) for a in sys.argv[1:4])
sys.path.insert(0, r"c:\source\vuckfield-textures\pipeline")
from vuckfield import photos, textures, trees  # noqa: E402

assert Path(trees.__file__).resolve().is_relative_to(Path(r"c:\source\vuckfield-textures\pipeline").resolve())
photos.TEXTURES_DIR = sets
textures.DISK_CACHE = None
for s in ("ambientcg-LeafSet024", "ambientcg-LeafSet019"):
    assert photos.available(s), s

region = "nursery-lane"
d = out / "regions" / region
if d.exists():
    shutil.rmtree(d)
shutil.copytree(src / "regions" / region, d)
for f in d.glob("tree_crown_*.glb"):
    f.unlink()
t = json.loads((d / "trees.json").read_text())
i = {f: t["fields"].index(f) for f in ("height_m", "crown_radius_m", "crown_variant")}
old_conifer_from = 3  # main's prototypes: 3 broadleaf, then 2 conifer
for row in t["trees"]:
    row[i["crown_variant"]] = trees.crown_variant(row[i["crown_variant"]] >= old_conifer_from,
                                                   row[i["crown_radius_m"]], row[i["height_m"]])
(d / "trees.json").write_text(json.dumps(t, separators=(",", ":")))
m = json.loads((d / "manifest.json").read_text())
protos = {"trunk": m["trees"]["prototypes"]["trunk"]}
for k in range(trees.CROWN_VARIANTS):
    protos[f"crown_{k}"] = trees._export_glb(trees.crown_mesh(k), d / f"tree_crown_{k}.glb")
    print(k, trees.PROTOTYPES[k], protos[f"crown_{k}"])
m["trees"]["prototypes"] = protos
m["trees"]["crown_kinds"] = {f"crown_{k}": kind for k, kind in enumerate(trees.CROWN_KINDS)}
m["trees"]["conifers"] = sum(1 for r in t["trees"] if trees.CROWN_KINDS[r[i["crown_variant"]]] == "conifer")
(d / "manifest.json").write_text(json.dumps(m, indent=1))
print("conifers", m["trees"]["conifers"], "of", len(t["trees"]))
