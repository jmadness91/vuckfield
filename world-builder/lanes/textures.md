# Lane: textures

Last updated: 2026-12-10 (session 8)
Folder `c:\source\vuckfield-textures`, branch `lane/textures`. Owns surface textures (D70):
`pipeline/vuckfield/textures.py`, `photos.py` (the CC0 sets, pinned), `ground.py` (the ground's vertex colours) and
`tools/fetch_textures.py`, which surface gets which texture (walls by building kind, roofs' coverings, ground, roads,
paving), the PBR maps in the glb materials (`glb.name_images`) and UVs (scale, and `textures.compact_uv` in
`build._export`; shared with care: meshes.py, glb.py, build.py, surround.py, roofs._wall_bands, roofs._roof_uv).
Roof caps (`roofs.ridge_caps`, `_creases`, `_caps`) are this lane's code on buildings' roofs: buildings reviews changes
to them. Not owned: geometry (buildings, town lanes), `unreal/` (unreal lane, through the coordinator).
Queue: `gh issue list --label lane:textures`. Unreal cameras: `world-builder/cameras/<issue>-<slug>.json`, committed
with the change (D89); check them with `unreal\Scripts\cameras.py check <file>`.

## Now
- #125 (D125.1) on main as da585e1..4252462 (closed): the photographic maps are made once and kept in `build/textures/<material>-<key>.<role>.jpg`
  (one cache per checkout, never committed). Only `cli.main` (every `python -m vuckfield build`) turns it on; the tests
  make their maps in memory. Nothing drawn changes, so there is no camera file.
- #127 step 1 (D127.1, ba8671f): QUICK-VERIFIED on 0e3a9b7 (`127-tarmac.json`, 7 of 7 pairs). Town agreed steps 2 and
  4 on #127 (its comment of 17:19): town makes `Streets.paved_by` (footway / paving / path) in `plan`; the materials
  and UVs are ours.

## Done this session
- #125 built, reviewed and gated:
  - The key covers textures.py and photos.py as imported (CRLF read as LF), numpy, scipy and Pillow, the material,
    and each kind with its parameters and its set's pins.
  - A miss links a temporary file into place with `os.link` (first written wins; every build reads it back) and
    prunes the material's older entries.
  - Measured: the first build (eec1147) had all 138 glbs byte-identical to main's (18877b1). Every one of the 91
    images has a single hash in every region; T_roof_clay is 273c52e7a942 in all 11.
  - Gate on main + #131, warm cache: 11 regions in 6.7 min (session 7: 10.2). The per-region seconds sum to 1,197,
    against 1,794 before; forge-rise went from 59 s to 12 s. This was under town's pytest.
  - A fresh process makes the 108 maps in 65.8 s and reads them in 0.6 s. They take 26.8 MB.
  - Review round 1 was PASS-WITH-NOTES; notes 1, 2, 4, 5 and 7 are fixed. Note 1: the code key is now read at
    import, not at the first map.
  - Mutants: 23 and 7 killed. The full pytest failed once, on my CLI test, because cli bound tmp paths inside
    test_inputs's world (lesson); fixed in 4252462.
- #135 narrowed (comment), left open. Within a checkout, every build reads one entry. An entry that is remade (a
  change to its inputs, a fresh checkout, another worktree) can still differ by a level, and the cause is unknown.

## Next
1. #127 step 2, on town's terms (#127, 17:19): footway asphalt = ambientCG Asphalt031, flags = Poly Haven
   concrete_pavement_02, paths = gravel_ground_01, a kerb material on the pavement's skirt; then steps 3 and 4.
2. #106, #100, #93. Owner answers on #114 (the woods' floor), #112, #113.
- Scratch files in the session scratchpad's `textures-s<n>\` (D108.6); candidate sets there too, never in data/cache.

## Known, not fixed
- #125: a corrupt cache entry is read until deleted by hand (it fails loudly when decoded); entries of renamed
  materials stay; in-process builds (conftest's, tools/street_ground.py) still make maps in memory. Deleting
  `build/textures` is always safe (the next build remakes it, about 70 s).
- Ground: the outer ring's grass is 4x larger (invisible past 5 km); the surround has no woods or fields of its own;
  the regions fade to countryside over the last 30 m at the world's edge. `build changed` does not rebuild the
  surround: after a ground change, `python -m vuckfield surround` (30 s; an old surround draws the same).
- #107: brown litter patches under single trees in a clearing are rough grass now; sunlit litter reads orange (#114).
- #95 (#100): caps on pitch breaks 19 m, one-sided 12 m, apex notches and junction slots; about 1 % of open eave
  length starts mid-course; semis' courses step at the party wall (geometry, #106); 423 mortared cap ends. Cap tests
  cannot see closing faces drawn on inner edges (#123 review, N14).
- D81/D82 (#93): 41 porches with a storey of their own; 19 doors under 1.71 m; hairline cracks in 15 buildings; doors
  whose floor flips between two bays (worst 0.41 m); 33 m^2 clad below the first floor.

## Blocked / waiting on user
- #114 the ground batch and the woods' floor (Unreal pairs and three options posted 2026-12-10); #112 slate ridges grey or
  red; #113 tile-hanging's painted shadow.
