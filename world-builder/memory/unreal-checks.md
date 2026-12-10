# Unreal checks

Every run of `unreal\Scripts\build_headless.ps1`, newest first (D108.3). The unreal lane adds an entry after each run
and keeps only the last run and "main is verified up to" in STATE.md's "Unreal check". Tiers (D89): 1 the contract
test, every push; 2 `-Quick` per batch (world level only: QUICK-VERIFIED); 3 `-Full` daily, and whenever `unreal/`
changes. Pairs live in `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\<camera file>-<sha>\`, each with
captions.txt; the owner's questions about them are `owner-ask` issues.

Entry: `## <date> <start>-<end>, <tier> on <sha> (<what it carried>): <verdict>`, then minutes by phase (pipeline,
befores, imports, levels + world, shots, afters, walks), what was paired, and anything that failed or was retried.

## 2026-12-10 01:22-01:39, -Quick on 351174a (town's #90, D93): AUTOMATION PASS, QUICK-VERIFIED
- 16.7 min: pipeline 10.8 (-Jobs 4, the editor alongside), world 0.5, shots 4.4, afters 0.5, smoke walk 0.2.
- 4 regions imported again; world 37 of 38 viewpoints; 150 m smoke walk; #90's 4 cameras paired
  (`90-driveway-paths-351174a\`: 01 the junction ramp gone; 04 a kink at the bottom: check).

## 2026-12-10 00:20-01:21, -Full on 2fedd7e (#89 D88, #96 D91, ground batch D92, #102 D90, tiers D89): AUTOMATION PASS
- 60.9 min: pipeline 15.6 (-Jobs 3; befores 3.1 and 7 pre-imports during it); levels + world 5.0; shots 16.7;
  afters 3.3; walks 19.9.
- 10 regions, world, 132 shots, 54 walks (all at 5x, none retried at 3x), 26 camera pairs; every mesh full-precision
  UVs, COLOR_0 kept. Diff report `reports\full-2fedd7e\`: 94 of 132 views changed (the ground batch, town-wide);
  baseline now 2fedd7e.
- Pairs: `96-semi-heights-2fedd7e\` (03 New Town's terrace: one roofline; 01, 06); `ground-batch-2fedd7e\` (02, 01,
  10 no tiling, the edge meets the surround; 05 Boothland Wood: the floor under dense trees near black, #107);
  `89-pavement-ends-2fedd7e\` (06, 08; the pavement ends are subtle at this distance; 05 Snatts Road).
- In no viewpoint: Buckswood Grange, way 424171404 (#18).

## Earlier runs, all PASS (2026-12-06 to 2026-12-09)
Detail in STATE.md at 0eb56c7, 1207d0c, c404b21, 7883952, d01a57c, fdcedaa, ce13b32, 3e48499, 6556749 and 57f7ea9, and
in `verified.json`. Their pair folders, newest first (the name gives the issue and commit):
- 2026-12-09: `kerbs-75-e72882f\` (06, 01, 02), `sills-94-e72882f\` (01), `roofs-95-e72882f\` (05, 06, 01),
  `doors-91-57152eb\`, `forge-rise-join-5886c88\` (01, 06, 07), `walls-80-83-84-5886c88\`, `landings-92-5886c88\`.
- 2026-12-08/09: steps-81, roofs-79, pavements-85, roads-19a, walls-78, walls-76, house-fronts-73, roofs-72-74,
  roofs-71-69, roads-19, roofs-55-52-53, grading-d61, semis-63, pavements-d58, outlines-41, rail-d56, fog-off-d55,
  buildings-d54, town-checklist-20cd5dd; their questions are in STATE.md at 57f7ea9.
- 2026-12-07: `hempstead-join-7a8b4ef\` (seams; the flat green past the edge, #54), `ridgewood-join-4bc4d60\`,
  `buildings-d50-f427253\`, `station-and-outlines-29615e0\`, `ringles-cross-join\`, `owner-2026-12-07\` (walls in
  tree shade #29, 09; the land past the edge from the air #17, 05).
