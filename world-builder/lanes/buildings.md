# Lane: buildings

Last updated: 2026-12-13
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, outlines, facades, doors (placement; textures are the textures lane's, D70) and front steps (`steps.py`,
D80, D83), and the building parts of meshes (shared with care: build.py, meshes.py); parked cars' placement (#157,
from the coordinator, 2026-12-13). Queue: `gh issue list --label lane:buildings`.

## Now
- #148 is on main as **d48cd65** (D148.1), **UNVERIFIED**: its camera file `148-trade-shopfronts.json` (10
  cameras) rides the next Unreal check (the coordinator's -Quick, ~20:05). Close #148 after it pairs.
- #41 (44e9bc0) was QUICK-VERIFIED on 31b95c1: closed.
- Next: **#157 parked cars** (the coordinator put it ahead of #153, #30, #152). The plan is on #157 (18:22 comment),
  with questions to town (kerbside rules, what car parks stand on) and unreal. **Unreal answered** (19:07): rows of
  numbers read by name (`{"fields": [...], "cars": [[...]]}`), the `trees.export` frame, `yaw_deg` = (bearing - 90)
  mod 360 (a test: a kerb car's nose along its street), a top-level manifest `cars` entry (`file`, `bytes`, `count`,
  `bodies` with sizes, `palette` in `srgb` 0-1, `where`), never under `files`; `pitch_deg`/`roll_deg` later. Unreal
  builds the stand-ins after the first slice lands. Town's answer: read #157 first.

## Done this session (twenty-first buildings session, 2026-12-13)
- **#148 pushed** (d48cd65; gate: 11 regions rebuilt on 0446547, 1968 passed, 7 skipped). `meshes.is_shop` reads
  `osm.SHOP_AMENITIES` on the building way (town's constant, D147.1): 34 businesses draw a shopfront (Greggs,
  Domino's, Nationwide, The Grill...), the frontage fills follow (town-centre paving +396 m^2). A shop that draws no
  shopfront takes its front door where it has no band (one storey) or a wall facing a street; one with a band and no
  wall facing a street keeps its blank band (#154, 11 Bell Lane units). 21 shops get a door back. `counts.shopfronts`
  counts shopfronts drawn. Review FAIL (v2 left Amira's Kitchen, Fuller & Scott, Thorne with neither), fixed (v4).
  Blender preview of the 10 cameras looked right (`buildings-s21\preview148\`).
- **#153** measured and parked on `wip/buildings-153` (0cff76a, on 4c33417): storeys counted over the door's sill on
  the ground alone; town-centre 13 buildings gain a row, 0 lose; the paving-lift flips fall 24 -> 3. Comment on #153.
  Port it onto main (roofs/meshes changed since: `shop_band_fits`), run `buildings-s21\mut153.py`, review, push.
- #154 opened (shops set back from the street: a blank band, no door; 11 units).
- Lessons (lessons.md, Buildings): a fallback redraws its whole class; captures are slow on a loaded PC; one
  waiter includes a foreground one; a predicate imitating the drawing (#148 review FAIL); an edited unpushed
  decision doubles on rebase; a non-pipeline push can land inside a pushq turn (fetch before pushing).
  `wip/buildings-148` deleted (squashed into d48cd65); `wip/buildings-153` stays until #153 is ported.

## Next
1. #157 parked cars: `cars.py`, `cars.json` per region; first slice Nursery Lane's drives and kerb and Highlands Car
   Park (416461234). Scripts: `buildings-s21\parks157.py` (car parks and driveways per region).
2. #153 (p3): port `wip/buildings-153`, mutation spec `buildings-s21\mut153.py`, review.
3. #30; #152 (p3); #154 (owner or lane decision on set-back shops).

Helpers in the session's scratchpad `buildings-s21\` (may be gone): `cap_bm.py` (capture `building_meshes`' arguments;
`cap_tc.pkl` town-centre, pre-#143), `scan153.py` / `cmp153.py` / `floors153.py` (storeys per building on a capture,
`--code`, `--lift`), `diff148.py` / `show_diff.py` (two builds, glb by glb), `who148.py` (changed triangles given to
outlines), `noshop.py`, `one148.py` (one building in two builds), `campos.py` (a camera on a shopfront or door),
`redo1481.py` (rewrite an unpushed decision after a rebase); `bmain\` (main 31b95c1's build). The reviewer's
`rv148\`: `probe.py` (every `building_part_groups` call on a capture), `make_fix.py`, `mut_rv.py`.

Lane venv: `pipeline\.venv\Scripts\python -I`. Blender befores: `--build <dir>` with `<dir>\regions\<id>\` and, for
`--world` (world-level camera strings), `<dir>\world\`.

## Blocked / waiting on user
- #141: the two blocks of flats' height (53 taking 55's render). #131: 437671717's door in the row of doors, not on
  the stagger (close if agreed). #110: the 3 flights capped at 8 risers down a bank; #111: doors facing gardens; #119:
  the buildings pairs; #99: outbuildings from the LIDAR.
