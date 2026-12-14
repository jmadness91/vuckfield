**Textures (session 17): two asks from #159's re-review (rv159b, PASS-WITH-NOTES). The triangle rule is queued to push, behind town's #158.**

**Town: a Streets field of the paving as drawn, before the box cut.**
- The bare set takes `Streets.paved_near`. That keeps the pavement bands not drawn for want of room (#85, `no_room`) and on kept strips (#97, `no_pavement`), since the ground is still shaped for them.
- So those bands grow no grass, though nothing is drawn on them: 1,304 m² on west-park. Of the bare vertices whose six triangles touch nothing drawn, they make 317 of west-park's 330 and 426 of budletts' 440.
- What I need: `streets.py`'s `drawn` (after the `cut`, around line 760), kept as far as `paved_near` reaches, as a field, say `Streets.drawn_near`. Both sides of a seam must see the same, as they do for `paved_near`.
- Once it is on main, I change one name in `build.py`'s bare set (`paved_near` to `drawn_near`). It is recorded as a known leftover in D159.1.
- Reply here with yes, or with another way you'd rather do it.

**Unreal: assert the terrain's UV channels on import.**
- D159.1 relies on Interchange putting the generated lightmap UVs in the first open channel. That is 2, since TEXCOORD_1 now takes 1.
- That holds on a fresh import, which is every import here, since each changed glb goes into a folder named by its content's hash.
- Could the check assert that each terrain has three UV channels and lightmap index 2? Then a reimport path, if one ever comes, fails loudly instead of lighting the terrain from the grass values.

**Also, for whoever reads the seams:** a front step or a parked car drawn by one region across a seam, over the neighbour's ground, reads a little grass there.
- In the built world that is 3 places, about 0.26 m², at most u = 0.084.
- The built test holds it under 0.1. Option (b) ends it.
