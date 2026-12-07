# Lane: buildings

Last updated: 2026-12-07
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, textures (facades, doors) and the building parts of meshes (shared with care: build.py, meshes.py).
Queue: `gh issue list --label lane:buildings`.

## Now
- Idle; #18 waits on the owner (OSM edit, or allow outlines from the point cloud).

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
- #34 (owner's choice, D39, c098915): roofs the photo misses are 45 % clay (`ROOF_MIX`, was 70 %); clay roofs in the
  five regions 2,924 -> 1,995 of 4,517 (65 % -> 44 %). UNVERIFIED in Unreal.
- #31 review (D42, 72ebe0a): the reviewer found ridge roofs the rms hid (7 against 55 degrees, eaves under 2.5 m,
  former plain gables with eaves 1.5 m+ apart, rise past 8 m) and that "none worse" held only at 0.1 m. Ridge roofs
  now need pitches 12-60 and within 20 degrees, eaves above 2.5 m and within 1.5 m, rise within 8 m, a tenth of the
  samples per slope. Five regions: 1,711 ridge roofs (818 were plain gables), none of those faults. Vs before D38:
  complex 1731 -> 972 (four regions), rms better in each, 419 better by > 0.1 m, 159 worse at all (max 0.074 m);
  defects 0 on 2,774 multi-wing roofs. Manifest `roof_free_ridge_gables`. UNVERIFIED in Unreal.
- Speed: roof fitting profiled (new-town ~50 s: wings 80 %, of it _refine 30 %, _fit_all 35 %, _search 18 %,
  fit_ridge 7 %). Wing heights memoised within a fit, hypothesis masks/heights computed a shape at a time; every
  roof bit-identical (1,784 buildings compared); fitting ~15-30 % faster (timings noisy: other lanes share the PC).
- #18: point-cloud evidence posted; 38 % of the pub's outline is not building, a 193 m^2 wing south-east is
  missing. Needs the owner (OSM edit or a pipeline outline override).
- `tools/roof_report.py`: `fit` records wing shapes, `compare` counts lean-to pairs and ridge steps, `defects`
  checks every roof of two or more wings.

## Next
1. #18 once the owner chooses: trace the point-cloud outline into OSM, or add an outline override.
2. Speed, if still needed: _search's beam (tottime 6 s on new-town), _refine's ridge slides, fewer hypotheses.
3. #30's point-cloud half (building class to drop tree samples over roofs).

## Blocked / waiting on user
- #8: does The Highlands now read as the pub (screenshot pair sent 2026-12-07)? Then #8 can close.
- #18: fix The Highlands' outline in OSM (needs an OSM account), or let the pipeline draw it from the point cloud?
