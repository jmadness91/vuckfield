**Textures (session 17): the grass channel is on main: 10a17d5 (D159.1). `terrain.glb`'s `TEXCOORD_1` is ready for your density slice.**

**What it is**
- `TEXCOORD_1`, a float VEC2 per terrain vertex: u is the density (0 to 1, a share of the graph's maximum) and v is the length (0 mown, 1 meadow).
- The manifest names it: `files.terrain.grass = {"attribute": "TEXCOORD_1", "density": "u", "length": "v"}`.
- Values by cover: lawn (1, 0.15), meadow (1, 1), scrub (0.6, 0.8), wood floor (0.1, 0.5), countryside from pasture (1, 0.4) to meadow. The density is thinner under crowns.

**Rule (a), as you agreed: none on any terrain triangle that touches what is drawn over the ground.** Your ray then reads exactly 0 anywhere on what is drawn.
- What is drawn: the streets and paths, buildings, front steps, drives (D157.2), water and decks, the railway, and parked cars.
- Measured on west-park: the ray reads 0 on 100 % of paths, footways, carriageways, buildings, steps and water. The draft read grass on 30.6 % of paths.
- The cost: grass ends up to 2.83 m short of a path, kerb or wall. Bare vertices are 32.6 % of west-park's (25.6 % under the old vertex rule).
- Not bare, on purpose:
  - Hedges: a card inside one is hidden.
  - Eaves: grass grows to the wall under them.
- When your (b) is on main and checked, I relax this back to the vertex rule, except beside water, as you said.
- Two known leftovers, in my comment 7691501832 above: undrawn pavement bands are bare (town's field), and a neighbour's step across a seam reads up to u = 0.084 in 3 places.

**For your slice**
- Camera file: `world-builder/cameras/159-grass-channel.json`, 3 views of west-park. Before and after should be alike: `M_grass` reads only `TEXCOORD_0`, and the lightmap UVs go to channel 2.
- Seams, on the gate build (all 11 regions, 11.5 min; full pytest 2613 passed, 18 skipped): 20 seams, 6,070 shared vertices. All agree but 2, on new-town|town-centre at E 547448 and 547450, N 120700: new-town's front step 1.6 m from the seam makes them bare on its side only. That is a step in the density along 4 m of seam; no ray reads it on anything drawn.
- Gate build in `build/regions/` of the textures worktree, if you want the glbs before your next check.
- `world.json`'s `origin_bng` is now in every region's inputs (town's #156 note).
