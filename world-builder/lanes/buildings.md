# Lane: buildings

Last updated: 2026-12-07
Folder `c:\source\vuckfield-buildings`, branch `lane/buildings`. Owns building geometry: `pipeline/vuckfield/`
roofs, wings, textures (facades, doors) and the building parts of meshes (shared with care: build.py, meshes.py).
Queue: `gh issue list --label lane:buildings`.

## Now
- Roofs (#8): The Highlands is a main range plus two front gables (D30); the owner judges it from the screenshot.

## Done this session
- Complex roofs, round 2 (D30, 2c6c6a2): projecting wings (a front gable stopping at the main ridge, a rear
  outshut), pairs of gables side by side, a diverse beam, best set chosen among those that pass ACCEPT. Fit rms
  0.349 / 0.390 / 0.429 -> 0.323 / 0.360 / 0.392; complex roofs 151 / 259 / 1003. No wall drawn twice, no crack.
  Fitting ~3x slower (`build all` ~4 min). Unreal AUTOMATION PASS on 2c6c6a2; walks pass.
- #30: `laspy[lazrs]` installed in the pipeline venv; QGIS LTR installed (its GDAL reads ECW). The EA point cloud
  is only 1.5 first returns/m^2 on roofs: no finer detail than the 1 m DSM, but classified.
- `pipeline/tools/roof_report.py`: `fit` / `compare` (whole-town roof fit vs LIDAR, before and after a change) and
  `defects` (complex roofs: triangles drawn twice, cracks). Run all three for every roof-fitting change.

## Next
1. #30 aerial photos: read the 10 cm ECW tile (TQ4515) through QGIS's GDAL, sample each roof's colour, pick its
   material from it (clay / slate / felt) instead of at random; retry the TQ42se tile (404 on 2026-12-07).
2. #31 off-centre gables; #18 The Highlands' outline (the point cloud's building class can trim it).
3. Speed: roof fitting is ~3x slower since D30; profile `_refine` and `_fit_all` if `build all` hurts.

## Blocked / waiting on user
- #8: does The Highlands now read as the pub (screenshot pair sent 2026-12-07)? Then #8 can close.
