---
name: build-region
description: Regenerate a region's meshes and manifest from source data and verify them. Use after pipeline code changes, data refreshes, or region definition edits.
---
# Build a region

From `pipeline/`:
1. `python -m pytest -q` - stop if red.
2. `python -m vuckfield build <id>` (add `--refresh` only to re-download OSM/LIDAR; cached otherwise).
3. `python tools/preview.py <id>` and **look at** `build/regions/<id>/preview.png`: roads on streets,
   buildings on plots, landmarks red, north up. Anything odd is a finding, not a footnote.
4. Compare the new `manifest.json` counts/triangles with the previous build's (outputs are not committed,
   D17: copy the old manifest aside before rebuilding). Explain every large change.
5. From repo root: `python world-builder/check.py`.
6. On the owner's PC: `unreal/Scripts/build_headless.ps1 -Regions <id>` (D11) and look at the screenshots.
7. Commit the code and region changes (never `build/`; check.py refuses tracked outputs) and push.
