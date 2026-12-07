# Lane: buildings

Last updated: 2026-12-07
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, textures (facades, doors) and the building parts of meshes (shared with care: build.py, meshes.py).
Queue: `gh issue list --label lane:buildings`.

## Now
- Idle after #30 (aerial-photo half) and #31; next pick from Next.

## Done this session
- #30, aerial-photo half (D35; 27cb135, 291f9ce): roof materials from roof colour in the EA's 2009 10 cm photos.
  TQ42se downloaded on retry. `pipeline/tools/aerial_photos.py` (QGIS's GDAL reads ECW) crops each region to
  `data/cache/<region>/aerial_rgb_2009.tif` (25 cm JPEG + coverage mask); `vuckfield/aerial.py` classifies (haze
  removed, vegetation and shade dropped, sunlit half: clay if warm, else slate); `meshes.roof_choice`: flat -> felt,
  colour tag, photo, tiles tag, old pick. Manifest counts `roof_materials`, `roof_material_sources`. CI seed
  refreshed with the four crops (30.3 MB) before the push; CI built them identically (counts match) and ran all
  351 tests. Photo decides 688 roofs (new-town 410/600, town-centre 265/1979, nursery-lane 8, harlands 5): clay
  72 % -> 42 %, 362 changed. Eye check (96 roofs at 10 cm, fixture): 37/39 tuning, 40/42 held out. Reviewer
  PASS-WITH-UNVERIFIED; its findings fixed. UNVERIFIED in Unreal: more slate roofs in New Town (no new materials).
- #31 (D38): a gable's ridge may lie anywhere across it, each slope its own pitch (`roofs.fit_ridge`), drawn as two
  lean-tos meeting exactly at the ridge; the wings must beat it when chosen. roof_report (all four regions):
  complex 319/259/150/1003 -> 165/143/87/495 (harlands/new-town/nursery-lane/town-centre); rms 0.360/0.360/0.323/
  0.392 -> 0.346/0.345/0.299/0.379; 473 better by > 0.1 m, none worse; two-lean-to complex roofs 300 -> 17, ridge
  steps 40 -> 10; defects: 0 drawn twice, 0 cracks on 2,479 multi-wing roofs. 449273799 is one roof (test).
  UNVERIFIED in Unreal: ~1,400 roofs reshaped (fewer wings), same files and materials.
- `tools/roof_report.py`: `fit` records wing shapes, `compare` counts lean-to pairs and ridge steps, `defects`
  checks every roof of two or more wings.

## Next
1. #34 (needs owner): the default roof mix outside the photo (70 % clay; the photo shows 42 %).
2. #18 The Highlands' outline (the point cloud's building class can trim it); #8 waits on the owner.
3. Speed: roof fitting ~3x slower since D30, a little more with D38 (`_refine`, `_fit_all`, `fit_ridge`).

## Blocked / waiting on user
- #8: does The Highlands now read as the pub (screenshot pair sent 2026-12-07)? Then #8 can close.
- #34: should roofs the 2009 photo does not reach follow its mix (about 45 % clay) instead of 70 % clay?
