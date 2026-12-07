# Lane: buildings

Last updated: 2026-12-07
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, textures (facades, doors) and the building parts of meshes (shared with care: build.py, meshes.py).
Queue: `gh issue list --label lane:buildings`.

## Now
- #31 off-centre gables (single-roof fit with the ridge position as a parameter; lean-to pairs become one roof).

## Done this session
- #30, aerial-photo half (D35; 27cb135, 291f9ce): roof materials from roof colour in the EA's 2009 10 cm photos.
  TQ42se downloaded on retry. `pipeline/tools/aerial_photos.py` (QGIS's GDAL reads ECW) crops each region to
  `data/cache/<region>/aerial_rgb_2009.tif` (25 cm JPEG + coverage mask); `vuckfield/aerial.py` classifies (haze
  removed, vegetation and shade dropped, sunlit half: clay if warm, else slate); `meshes.roof_choice`: flat -> felt,
  colour tag, photo, tiles tag, old pick. Manifest counts `roof_materials`, `roof_material_sources`. CI seed
  refreshed with the four crops (30.3 MB, 15:51) before the push; CI cache key follows sources.py.
  Photo decides 688 roofs (new-town 410/600, town-centre 265/1979, nursery-lane 8, harlands 5): clay 72 % -> 42 %,
  362 changed. Eye check (96 roofs at 10 cm, fixture): 37/39 tuning, 40/42 held out; 8 lawn outlines unanswered.
  Reviewer: PASS-WITH-UNVERIFIED; its findings fixed (one haze for the flight, stale crop refused, offline tests
  fail not skip, corrupt zip refused). Tests 351 passed; check OK.
  UNVERIFIED in Unreal: more slate roofs in New Town (no new materials or files; same three roof textures).
- `tools/roof_report.py`: `fit` records wing shapes, `compare` counts lean-to pairs; `defects` checks every roof of
  two or more wings.

## Next
1. #31: off-centre gables, then roof_report fit/compare/defects on all four regions, handoff.
2. #34 (needs owner): the default roof mix outside the photo (70 % clay; the photo shows 42 %).
3. #18 The Highlands' outline (the point cloud's building class can trim it); speed: roof fitting ~3x slower
   since D30 (`_refine`, `_fit_all`).

## Blocked / waiting on user
- #8: does The Highlands now read as the pub (screenshot pair sent 2026-12-07)? Then #8 can close.
- #34: should roofs the 2009 photo does not reach follow its mix (about 45 % clay) instead of 70 % clay?
