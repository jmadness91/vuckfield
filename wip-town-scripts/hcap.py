"""#73 capture: a build's inputs to streets.shape and to building_meshes (buildings.glb), plus the ways (water) and
decks that make up what may not be raised. Usage: python -I hcap.py <pipeline dir> <out dir> <region> [...]"""
import pickle, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from vuckfield import build, meshes, streets, water
out = Path(sys.argv[2])
class Stop(Exception):
    pass
for rid in sys.argv[3:]:
    seen = {"decks": []}
    init, shape, outline, deckf, bm = (meshes.GroundBeyond.__init__, streets.shape, water.outline,
                                        streets.deck_footprint, meshes.building_meshes)
    def remember(self, *a, **k):
        init(self, *a, **k)
        seen.setdefault("beyond", self)
    def grab_shape(grid, plan, world_area=None, spare=None):
        seen.update(plan=plan, world_area=world_area, spare=spare)
        return shape(grid, plan, world_area, spare)
    def grab_outline(ways, near):
        if "ways" not in seen:
            seen.update(ways=ways, near=near)
        return outline(ways, near)
    def grab_deck(d):
        seen["decks"].append(d)
        return deckf(d)
    def grab_bm(ways, region, surface, fitted=None, **kw):
        if kw.get("stats") is not None:  # buildings.glb's call (landmarks' have no stats)
            seen.update(bm=dict(ways=ways, region=region, fitted=fitted, **{k: v for k, v in kw.items() if k != "stats"}))
            (out / f"{rid}.pkl").write_bytes(pickle.dumps(seen))
            raise Stop
        return bm(ways, region, surface, fitted, **kw)
    meshes.GroundBeyond.__init__, streets.shape, water.outline, streets.deck_footprint, meshes.building_meshes = (
        remember, grab_shape, grab_outline, grab_deck, grab_bm)
    out.mkdir(parents=True, exist_ok=True)
    try:
        build.build(rid, out_dir=out / "tmp" / rid)
    except Stop:
        print("captured", rid, flush=True)
    finally:
        meshes.GroundBeyond.__init__, streets.shape, water.outline, streets.deck_footprint, meshes.building_meshes = (
            init, shape, outline, deckf, bm)
