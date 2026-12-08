# Lane: town

Last updated: 2026-12-08
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, world, region, sources,
rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- M5 "the whole town": 8 regions joined (ridgewood added, Unreal PASS on 4bc4d60). Next per D33: the strip west of
  nursery-lane (#32).
- The D52/D53 batch passed the Unreal check of 2db228e (2026-12-08). #49's follow-up (D56) is UNVERIFIED in Unreal.

## Done this session (fourth town session, 2026-12-07/08)
- **#32: region 8 `ridgewood`**, E 547000-548600 x N 118900-119500.
  - Pushes: CI seed first (93.8 MB, 8 regions), then the definition a00d442, the join 4bc4d60, review fixes 0af848c.
  - 228 buildings. Landmarks: Ridgewood Village Hall, Hereford Way, The Health Boutique.
  - World walks: highlands-to-hereford-way 1081 m, nursery-lane-to-village-hall 1377 m,
    nursery-lane-to-health-boutique 1359 m. Every seam gap is 0.0.
  - Review: FAIL on the Lewes Road leg (it detoured by footways). Fixed, plus a new test that every walk stays in
    its own bbox.
  - Unreal check of 4bc4d60: PASS.
- **#44 water held to its banks**, ca3f304, D51. The outline stands at most 0.25 m over the ground (was up to 2.13 m).
- **Batch 9d80b91..7b314bf**, UNVERIFIED in Unreal. On main as e8bdbf8, 3997413, d0babbf, 6ac4436, 7b314bf.
  - #40 (D52): pavements rise from the kerb at most 0.03 m + 1:25.
  - #49 and #51 (D53): track level at the higher rail; rails flush at level crossings; steel rails, darker sleepers.
  - #48: trees searched 30 m past the edge and kept by crown peak.
  - #57: trunks out of water.
  - #50: water stations phased from the way's start; edge slivers kept.
  - #46: ringles-cross viewpoint moved; hempstead `level-crossing` viewpoint added.
  - New tool `pipeline/tools/render_view.py`: a numpy z-buffer render of any viewpoint in ~15 s.
- **Review of the batch** (reviewer, 7b314bf):
  - PASS: #48, #50, #57. Closed.
  - PASS-WITH-UNVERIFIED: #44 and #51, closed. #46 reopened: GitHub closed it from the commit, and its Done-when is
    the Unreal shot.
  - FAIL, still open, findings on the issues:
    - #40: a plan-view zigzag remains; about 8,760 m² of paving is now under the terrain, up to 2.75 m.
    - #49: ground pokes through the bed in about 25 m², up to 9 cm. On a way with any bridge, the bed slab floats
      0.05-0.34 m over the grass (rail.py takes `on_deck` per way). Ballast walls up to 1.14 m.
  - Platform #10: the top moved 0 to +29 mm.
- **Issues opened**: #57 (trunks in water, fixed), #59 (buildings lane: the ridgewood estate is newer than the
  LIDAR and the 2009 photo), #60 (a pond with no basin in the DTM).
- **Went wrong**: a bare `git stash pop` popped the buildings lane's stash. It was restored exactly within minutes
  (lessons.md). The #46 commit closed its issue on GitHub early.

## Next
1. **#49**: take `spans` per point, not per way (rail.py `track_meshes`: `on_deck`). Keep the bed at or over the ground
   between the rails. Smooth the crossing's ramp (#51's kink). Then rebuild town-centre and hempstead, and
   re-measure with the reviewer's scripts (scratchpad `review-batch\scripts`, lost on reboot).
2. **#40**: cap how deep a bank may cover paving, or grade the terrain under streets (D52's rejected alternative).
   Compare the Unreal screenshot of west-park `seam-east-rocks-road`.
3. **#32**: the strip E 547000-547400 x N 119500-120150 (138 buildings, 14 hanging off nursery-lane's edge, and
   30 Red Clover Road drawn by none). Then #42, #43, #60, #35, #36; #27 (D55: the owner keeps the red
   highlights, so a landmark road is highlighted on both sides of every seam).

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- Unreal check of 7b314bf: Rocks Road, rails, the crossing, the pub, the water seams, the platform (+0-29 mm).
