# Unreal checks

Every run of `unreal\Scripts\build_headless.ps1`, newest first (D108.3). The unreal lane adds an entry after each run
and keeps only the last run and "main is verified up to" in STATE.md's "Unreal check". Tiers (D89): 1 the contract
test, every push; 2 `-Quick` per batch (world level only: QUICK-VERIFIED); 3 `-Full` daily, and whenever `unreal/`
changes. Pairs live in `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\<camera file>-<sha>\`, each with
captions.txt; the owner's questions about them are `owner-ask` issues.

Entry: `## <date> <start>-<end>, <tier> on <sha> (<what it carried>): <verdict>`, then minutes by phase (pipeline,
befores, imports, levels + world, shots, afters, walks), what was paired, and anything that failed or was retried.

## 2026-12-15 17:17-17:58, -Full on 125c37f (the pause's full: unreal's #159 D159.3 with #185 and the tyres at D157.6's wheel points; town's #177 car parks; textures' #172 drive pavers and D159.2; everything since 7f5a5d2): AUTOMATION PASS
- 40.2 min, by phase (5a70592's clean run in brackets; the lanes were paused, nothing else ran on the PC):
  - pipeline 0.5: nothing rebuilt (the gate's `build changed` at 16:45-16:57 had built all 11 on 125c37f).
  - befores 0.2, 17:17:41-17:17:52: 9 cameras (172-drive-pavers 4, 177-car-parks 5) on the world level as verified
    on 7f5a5d2.
  - levels + world 13.0, 17:17:52-17:30:50 (12.3): budletts 63 s (59), forge-rise 38 (34), harlands 83 (75),
    hempstead 81 (77), new-barn-lane 39 (36), new-town 73 (74), nursery-lane 50 (54), ridgewood 62 (53),
    ringles-cross 72 (62), town-centre 111 (105), west-park 85 (87), world 21 (21).
  - shots 4.1 (4.2): 102 region views, 42 world views. Afters and #128's diagnostic 0.4.
  - walks 21.9, 17:35:19-17:57:13 (21.9): the regions' 11.6, the world's 10.3; all at 5x, none retried.
  - selftest, quit, record and the diff 0.2; `AUTOMATION: PASS (full)`.
- **The Unreal step: 39.7 min** (39.4 clean): a second clean measure; the +0.3 is all levels + world (#177's car
  parks and #172's drives in roads.glb in every region, the new reads below).
- **#159 D159.3 verified:** every region's report reads `queries_alone {'water': 0}` (each water solid to object
  queries alone, `use_default_collision` off: #185) and `uv_sets {'terrain': [[2, 2, 1]]}` (the grass channel 1 among
  2, the lightmap UVs built into 2). #157: "every parked car drawn on its ground" 36 of 36, the worst 0.1 cm, the
  tyres at the cars' own wheel points. #168: `DEVTOOLS selftest: PASS (36 checks)` on the world level.
- M_Water's cosmetic warning once (17:18:20, `No inputs to Single Layer Water Material` while budletts' water saves),
  down from 4: Default Lit before `materials.clear` (#175) took three of them.
- 10 of 144 views changed by over 1.0 % against 7f5a5d2: world/harlands--seam-north-hospital 15.6 % and the region's
  12.8 %, world/new-barn-lane--seam-north-shepherds-way 8.8 % and the region's 8.8 % (car parks as hard standing,
  #177), ridgewood/ridgewood-village-hall 2.5 % (its car park), town-centre/aerial-high-street 1.5 %,
  world/west-park--seam-east-bell-lane 1.5 %, town-centre/overview 1.5 %, hempstead/manor-primary-school 1.2 %,
  nursery-lane/nursery-lane 1.0 % (#172's drives). **CHECK for town (#177):** hedges stand on the new asphalt inside
  the car parks' outlines (hospital, Shepherds Way, The Alma).
- Pairs (each judged in its captions.txt):
  - `172-drive-pavers-125c37f\`: PASS; 02 the herringbone close up behind the van, 04 five drives red from the air.
    01's auto caption "no visible change" (0.68 %) is wrong: the drive's mouth reads red. 03 does not show the drives.
  - `177-car-parks-125c37f\`: PASS; 01 Highlands' bays asphalt with the 22 cars on it, 04 Luxford Field one surface,
    05 The Alma one surface across the seam (hedges in it: the CHECK above).
- `imports: 183 imported, 182 reused`; pruned 36 earlier import folders (743 MB). New bytes since 7f5a5d2: roads.glb
  and terrain.glb in every region, trees.json in forge-rise, new-town and west-park, cars.json in nursery-lane. Diff
  `reports\full-125c37f\`; baseline now 125c37f.

## 2026-12-15 15:35-15:49, -Quick on 3d87dc9 (town's #174 drive tops, textures' #171 D171.1, buildings' #157 D157.6 3203bdd): AUTOMATION PASS
- 14.6 min, by phase (the run's own split; the Unreal step started with the pipeline):
  - befores 0.5, 15:36:07-15:36:38: 15 cameras (157-wheel-points 4, 171-recreation-grounds 8, 174-drive-tops 3) on
    the world level as verified on 7f5a5d2.
  - pipeline 12.2 (11.7 building): all 11 rebuilt (code), 4 at a time; town-centre 699 s, ringles-cross 288,
    west-park 184, new-town 124, budletts 118. The pre-imports ran beside it, 15:39:09-15:43:38 (10 regions).
  - world level 15:47:36 (`world: PASS - 11 regions in place`); `imports: 15 imported, 241 reused`.
  - shots 1.0 (42 world views), afters 0.4, #128's diagnostic 0.0, smoke walk and selftest 0.3; done 15:49:37.
- 0 of 42 views changed by more than 1.0 % against 7f5a5d2. #168: testing tools attached and passed.
- The load (`sample_jobs.ps1` every 2 min): CPU 3 % at launch (textures' `pushq.py wait`, buildings' roof_report);
  97-100 % through the pipeline's four builds, 25-62 % after. In the Unreal step: town's full pytest (the push turn's
  holder, #177) and buildings' `build all --jobs 1`.
- Pairs (each judged in its captions.txt):
  - `157-wheel-points-3d87dc9\`: PASS; 02 the van level on its drive behind a flush mouth.
  - `171-recreation-grounds-3d87dc9\`: PASS; 03 Victoria's path gravel to asphalt, 08 Harlands' pasture to lawn.
    05 a CHECK for textures (the wood floor in view still litter; the camera MOVED 10 degrees off its target).
  - `174-drive-tops-3d87dc9\`: PASS; 02 the drive on one line from the pavement, the van level on it.
- Tyres on this build (unreal's `tyres.py`, the stand-ins at D157.6's wheel points, `cameras.Scene` with the landmark
  roads as ground): drive within 2.6 cm, kerb 1.4, car park 7.5 (the twisted bay, #177). On Scene alone (landmark
  roads solid) the kerb reads up to 4.3 cm.

## 2026-12-15 12:40-13:23, -Full on 7f5a5d2 (the opening -Full: unreal's #176 2048bfb D176.1, buildings' #153 cameras re-aimed a895c23; D108.12's trial under load): AUTOMATION PASS
- 43.3 min, by phase (5a70592's clean run in brackets):
  - pipeline 0.5: nothing rebuilt (main's pipeline inputs unchanged since 5a70592). `new bytes since 5a70592: none`.
  - befores 0.3, 12:40:42-12:41:09: 13 cameras (153's 10 re-aimed, 176's 3) on the world level as verified (none).
  - levels + world 15.2, 12:41:09-12:56:18 (12.3): every level slower, by 6-45 %: budletts 83 s (59), forge-rise
    45 (34), harlands 93 (75), hempstead 112 (77), new-barn-lane 43 (36), new-town 79 (74), nursery-lane 62 (54),
    ridgewood 67 (53), ringles-cross 74 (62), town-centre 120 (105), west-park 106 (87), world 25 (21).
  - shots 4.2 (4.2): 102 region views, 42 world views. Afters 0.3 and #128's diagnostic 0.1.
  - walks 21.9, 13:01:06-13:23:01 (21.9): the regions' 11.6, the world's 10.3; all 56 at 5x, none retried.
  - selftest, quit, record and the diff 0.3.
- **The Unreal step: 42.8 min** (39.4 clean; the run's 43.3 less the pipeline's 0.5, as 5a70592's 39.9 - 0.5).
  **D108.12's trial under load: kept**, under its 43.3 limit (+10 %) by 0.5 min. All of the +3.4 is levels + world
  (+2.9) and the befores (+0.3, none in 5a70592); shots and walks did not move.
- The load (`Win32_Process` every 2 min, 22 samples): through levels + world, CPU 56-100 % (mostly 96-100): town,
  the push turn's holder (#174), `build changed --jobs 2` throughout; buildings `build changed --jobs 1` to 12:47 and
  `test_cars.py`; textures one region at a time (town-centre, ridgewood, harlands, hempstead, new-town): up to four
  region builds beside the editor's imports. Through the walks, CPU 26-63 %: town's full pytest to about 13:17,
  textures' last build, `test_ground.py` and a mutate run, buildings' probes and `test_cars.py`.
- PC at launch (12:39:52): no editor, no Blender; buildings `build changed --jobs 1` (west-park), textures `build
  town-centre`, textures `pushq.py wait`.
- **#176 verified:** 0 of 144 views changed by over 1.0 % against 5a70592 (whose editor ran with
  `r.Shadow.Virtual.Enable=1`), the most 0.14 % (world/forge-rise--seam-south-boothland-wood). The log still reads
  `Using Highest Feature Level of D3D12: SM5`. The editor's SM6 toast is not logged: the owner's next open confirms it.
- #157: "every parked car drawn on its ground" 36 of 36 again. #168: `testing tools: PASS (36 checks)`.
- M_Water's 4 cosmetic warnings again (12:41:35, `Failed to compile Material for platform PCD3D_SM5` while it is
  emptied before its rebuild): Default Lit before `materials.clear` (next).
- `imports: 183 imported, 182 reused`; `pruned: no earlier import folder`. Diff `reports\full-7f5a5d2\`; baseline now
  7f5a5d2.
- Pairs: `176-shadows-sm5-7f5a5d2\` (01 gardens into the sun, 02 Sawmill Close: before = after, 0.00-0.01 %, as
  meant); `153-storeys-over-ground-7f5a5d2\` (re-aimed; before = after, as the level held D153.1: 03 North Row, 02
  and 06 the clearest; 08 a minor CHECK for buildings, Maltmead Cottage's top).

## 2026-12-14 10:45-11:26, -Full on 5a70592 (the pause's -Full again, with unreal's #175 fix 5a70592; carries everything below on 7fada0e): AUTOMATION PASS
- 39.9 min, by phase:
  - pipeline 0.5: nothing rebuilt (7fada0e's run built all 11 and nothing changed since).
  - befores: none shot; the 7fada0e run's were kept.
  - levels + world 12.3, 10:45:54-10:58:11 (9.6 on 2b2437b): 11 region levels at 34-105 s each (town-centre 105),
    then the world in 21 s. `imports: 183 imported, 182 reused`: 44 more files than 2b2437b's 139 (hedges, crowns).
  - shots 4.2: 102 region views and 42 world views. Afters 0.5; #128's diagnostic 0.1.
  - walks 21.9, 11:03:09-11:25:04: the regions' 11.5, the world's 10.3 (2b2437b: 21.9, the same).
  - selftest, quit, record, reports and the prune 0.8.
- **The Unreal step: 39.4 min** (2b2437b: 35.6). D108.12's clean baseline: every lane was parked. The +3.8 min is
  in levels + world (+2.7, more files to import) and shots (+0.2); the walks are unchanged.
- PC at launch (10:45, `Win32_Process`): no Python job, no other editor, no Blender.
- **#175 verified:** M_Water was rebuilt over its saved asset and compiled. The 8 regions with flowing water pass
  "flowing water drawn with M_Water", and every region's map check passes (budletts and forge-rise included).
  - M_Water logged 4 compile warnings at 10:46:14, during its rebuild: the material is still Single Layer Water
    while it is empty. Cosmetic: set the shading model to Default Lit before clearing (next session).
- **#157:** "every parked car drawn on its ground": 36 of 36 (wheels stance), worst 0.1 cm.
  - Parts: 74 paint, 36 glass, 144 tyres, as wanted.
  - Every walk passed, including the 8 past kerb car 8.
- **#168:** `testing tools: PASS (36 checks)`; the level's stamp reads `commit=5a70592`.
- **#158's merged hedges:** 141 s of import slots over 11 regions, against 747 s for f9847c4's 820 meshes (5.3x).
- `pruned 93 earlier import folders (2159 files, 1069 MB) in 2.2 s`.
- Diff `reports\full-5a70592\` against 2b2437b: 132 of 144 views changed by over 1.0 %.
  - New bytes since 2b2437b, 59 files: hedges.glb, terrain.glb (#159's TEXCOORD_1), the 8 crowns and trees.json in
    all 11; buildings.glb in 8; water.glb in 8; nursery-lane's roads.glb (drives) and cars.json.
  - Explained like the quick's: hedges (new in all 11), leaf cards (every region), ripples. Then cars and drives
    (nursery-lane) and storeys (#153).
  - The world views match f9847c4's quick (both against 2b2437b) within 0.27 % but one:
    forge-rise--seam-north-the-smithy, 10.8 -> 30.4 %, a building on the corner whose storeys moved (#153). Its
    region twin reads 29.6 %.
  - budletts/pig-and-butcher (26.4 %): the dark smear in the pub's roof valley is in the region level too, so it is
    not a join artefact. New since 2b2437b, so hedges or leaf cards are the suspects. An experiment (hide the hedges,
    distance fields off) is next session's.
- Pairs, judged in each captions.txt, in `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\`:
  - `157-parked-cars-5a70592`: as meant. 04 the kerb row, 01 the car park, 05 a car on a sloping drive.
    CHECK for town: the car park's bays are grass, so the cars stand on lawn.
  - `157-drives-5a70592`: as meant. 01 from 15 m up, 02 a drive flush at its mouth.
  - `153-storeys-over-ground-5a70592`: 02 as meant. CHECKs for buildings:
    - 08's first-floor row sits under a wide blank band.
    - 01 shows three rows, not the caption's four.
    - 03, 05, 06 and 07 show no visible change (0.56-0.96 %): 05 has two rows before and after.
  - `159-grass-channel-5a70592`: 0.00 % in all three, as meant.

## 2026-12-14 09:46-10:32, -Full on 7fada0e (everything since f9847c4's quick: #157 cars e8f84b3 D157.4, drives 8fa15a1 D157.2, wheel plane af55dac D157.3, junction mouths f8d9069 D157.5; #153 storeys 76cdee3 D153.1; #158 hedges merged d575116 D158.3 and trees' context feffef9 D158.4; #159's grass channel 10a17d5 D159.1): AUTOMATION FAIL (#175)
- budletts FAIL: `water on M_Water`: `M_Water does not compile: ['The material can contain only one Single Layer
  Water Material node']`.
  - UE 5.8's `delete_all_material_expressions` leaves (n - 1) // 2 of n nodes, so the rebuild kept the last
    build's water output (#175).
  - forge-rise FAIL, `M_water does not use T_water_N`: its map check ran against budletts' broken M_Water in
    memory, a knock-on.
  - Everything else passed: the 9 other levels, the world, 42 of 42 views, every walk, the cars check and the
    testing tools.
  - The fix, 5a70592 (`vuckfield_ue/materials.py`): review rv175 PASS-WITH-NOTES, all fixed; mutants 13 of 13.
    The run above re-ran it.
- 46.3 min, by phase:
  - pipeline 13.0: all 11 rebuilt at `-Jobs 4` (town-centre 744 s, the others 23-285 s). 8 regions were
    pre-imported during it.
  - befores 0.6: 19 cameras of four files.
  - levels + world 6.6, 09:58:40-10:05:17. Shots 4.0, afters 0.5, walks 21.9.
  - hedges' import slots: 218 s over 11 regions (747 s on f9847c4).
- PC at launch (09:46): only the coordinator's docs pytest (main checkout, ~25 s).

## 2026-12-14 06:20-06:55, -Quick on f9847c4 (textures' #158 leaf cards 302ce38 D158.1 and #156 T_water_N 31f65af D156.4; town's #158 hedges da718b9 D158.2; unreal's be18542..2f324e3 and D168.2 41d8219..eaaa193): AUTOMATION PASS, QUICK-VERIFIED
- 34.5 min (17.8 on e29ad25), by phase:
  - befores 0.4: 13 cameras of three files, 06:21:35-06:21:56, the editor up from 06:20:22.
  - pipeline 15.6, 06:20:18-06:35:50: 11 of 11 built in 14.9 min at `-Jobs 4`. Town-centre took 894 s, the
    others 24-290 s. Only 4 regions were pre-imported during it (harlands, ringles-cross, west-park, budletts):
    each import took 1.5-4.1 min.
  - the Unreal step 18.8, 06:35:50-06:54:35:
    - imports + world 16.7: the other 7 regions at 1.5-4.3 min each (town-centre 4.3), then the world level.
      `imports: 183 imported, 30 reused`.
    - shots 1.1: 42 world views. Afters 0.3. Smoke walk and the #168 selftest 0.4.
- **Why it was slow: hedges.glb.** Each region's hedges are one mesh per hedge: 820 meshes over 11 files, 13-130 a
  region, each imported, built and saved as its own asset.
  - Hedges took about 14 of the run's ~27 import minutes: town-centre's 130 in 142 s, ridgewood's 81 in 57 s.
  - At e29ad25 all 11 regions were pre-imported inside a 14.2 min pipeline. Here imports fell behind after the
    fourth.
  - This costs only when hedges' bytes change. Asked of town on #158: a few meshes a region would cut it.
- PC (D108.12):
  - At launch (06:20): town's full pytest (from 06:12), textures' build of west-park (from 06:18:48) and a pytest.
    Buildings' `build changed --jobs 3` (06:06-06:20) ended just before.
  - Pipeline step: textures' single build and a mutate.py; buildings' probe and a pytest.
  - Unreal step: textures and town each ran `build changed --jobs 2` from 06:36-06:37 (four builds); the CPU
    read 100 % at 06:48.
  - The Unreal step here is imports, not walks, so it says nothing of D108.12's trial (2b2437b's 35.6 min).
- **#168:** `testing tools: PASS (36 checks)`. `report_world.json` `build_stamp` is
  `["vuckfield_build", "commit=f9847c4", "built=2026-12-14T06:36:00"]`, and the step `build stamp` is ok.
  The selftest's 36th check: `{"commit": "f9847c4", "built": "2026-12-14 06:36", "from": "level"}`, one stamp.
- Diff `reports\quick-f9847c4\` against 2b2437b: 41 of 42 world views changed by over 1.0 % (1.1-26.4 %).
  - Every one is the hedges (new in all 11 regions), the leaf cards (8 crown prototypes, every region) or the
    ripples.
  - New bytes: hedges.glb, the tree crowns and trees.json in all 11; water.glb in the 8 with water.
  - budletts/pig-and-butcher (26.4 %): hedges along its corner. A dark smear in the pub's roof valley is new,
    though its buildings.glb is unchanged: lighting, to look at in the -Full's region shot.
- Pairs (captions judged):
  - `156-water-ripples-f9847c4\`: 02 under the bridge is the best view, calmer broad swells instead of water_n's
    chop; 01 and 03 the banks. Strength 0.6 kept.
  - `158-hedges-f9847c4\`: 01 a garden hedge along a path; 03 and 04 one hedge across each seam. 02 from 30 m up
    is the CHECK: the shrubs read as flat-topped blocks.
  - `158-leaf-cards-f9847c4\`: 02 clumps of beech leaves with sky between them instead of stretched plates; 04
    conifer sprays; 03 Eastbourne Road; 05 the same mean colour from the air.
- Camera notes:
  - 156-water-ripples/ripples-river-uck was MOVED +10 degrees: on 2b2437b's level its line met the bank at 33 m.
  - 158-leaf-cards' three NOT CLEAR views are as their file says (the crown is the subject).

## 2026-12-13 22:13-22:50, -Full on 2b2437b (the pause's land: unreal's #149 D149.1 and #128's pin D128.1 from wip/unreal-149 as 334731f, M_Water #156 D156.3 6ca40b8 + 2b2437b; town's #156 0aaa571 D156.2; everything since 9223d56's full, quick-verified at e29ad25): AUTOMATION PASS
- 36.4 min (37.5 on 9223d56), by phase:
  - pipeline 0.5: nothing rebuilt (build/ at 7c5e172, and no pipeline input has changed since).
  - befores 0.2: 5 cameras of two files, 22:13:48-22:14:01.
  - levels + world 9.6, 22:14:01-22:23:38 (10.1 on 9223d56): 11 region levels at 30-72 s each, then the world in
    20 s. `imports: 139 imported, 139 reused`.
  - shots 4.0: 102 region views and 42 world views, 22:23:44-22:27:42.
  - afters 0.1; #128's diagnostic 0.1.
  - walks 21.9, 22:28:01-22:49:54: the regions' 11.5, the world's 10.3. That equals 9223d56's 21.9, so pinning PIE
    at 100 % costs the walks nothing.
  - quit, record, reports and the prune 0.1.
- PC at launch (22:13, `Win32_Process`): no Python job, no other editor, no Blender. Every other lane had stopped
  for the pause, and the queue was empty.
- **#128's pin (D128.1):** `screen percentage (was, pinned)`: RealTime mode 1 -> 0, NonRealTime 2 -> 0, 100 -> 100.
  - Its shots match the sharp sessions. Laplacian energy against 9223d56's dense full (`experiments\states-128\`):
    median 1.05, 0.97-1.16, sharper in 40 of 42. Against 31b95c1's quick: 1.05.
  - So the pin flagged nothing. 9223d56's baseline was itself a sharp session, so the expected flood of flags never
    came. This run's shots are now `baseline-full`.
- **#149:** `pruned 54 earlier import folders (2828 files, 2157 MB) in 1.7 s`. The next editor start should log no
  `Failed to load '/Game/Vuckfield/Regions/...'`; this run's log has none.
- **M_Water (#156):**
  - The check "flowing water drawn with M_Water" passed in the 8 regions with flowing water, 1 slot of 1 each.
  - The world report carries no such check: the world reuses the region levels' re-parented instances, and the
    afters, shot in the world, show M_Water.
  - "No inputs to Single Layer Water" was logged 4 times (cosmetic; a review note).
- New bytes (#146): since 9223d56, in every region.
- Diff `reports\full-2b2437b\` against 9223d56: 7 of 144 views changed by over 1.0 %, all explained. None is the pin.
  - budletts/village-hall, 12.79 %: flags now run along the hall's front (#147/#148, trade flags). They end on a
    diagonal across the footway at the hall's corner: a note for town and buildings.
  - hempstead/seam-west-framfield-road, 5.68 %, and its world twin, 7.56 %: the east footway is gone where the bank
    stands on it (D97.1, town's #97, as meant). The centre line is drawn (D127.5).
  - town-centre/bridge-side, 6.25 %, and river-uck, 4.48 %: M_Water.
  - town-centre/high-street-mid, 1.66 %, and high-street-shops, 1.00 %: centre and give-way lines (D127.5),
    shopfronts (D148.1), and the flags further along (D127.4/D147.1).
- Pairs, judged in each captions.txt, in `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\`:
  - `156-m-water-2b2437b`: as meant. A murky, dark brown-green Uck, the bed hidden, its ripples catching the sky,
    where the glTF material drew a clear blue mirror. 02 (under the bridge) shows the ripples best.
  - `156-water-flow-2b2437b`: as meant. Town's flow is drawn through M_Water: the glTF material never showed it.
    01-02 repeat 156-m-water's poses. cameras.py swung 03 +10 degrees off the bank's grass.
- The land itself:
  - wip/unreal-149 was merged, and 1ba607a + 1e0711b were cherry-picked (not e50aed4).
  - The gate was a full pytest: 2088 passed in 13.2 min.
  - `cherry-pick --cleanup=verbatim` did not stop `--continue` from stripping the `#156` subject. The fix was to
    redo it as `cherry-pick -n`, then `commit --cleanup=verbatim -C 1ba607a`.

## 2026-12-13 20:05-20:23, -Quick on e29ad25 (town's #143 d7aadbb and #145 9f90dca D145.1, textures' #127 step 4 0446547 D127.5, buildings' #148 d48cd65 D148.1; unreal's experiment.py 8c51cdd, outside the fingerprint; docs since 31b95c1): AUTOMATION PASS, QUICK-VERIFIED
- 17.8 min (17.6 on 31b95c1), by phase:
  - pipeline 14.2: -Jobs 4, all 11 regions rebuilt for code in 13.6 min, then world, surround and plan.
    town-centre 815 s is the critical path (806 on 31b95c1); the others took 22-264 s.
  - befores 0.65: 25 cameras of four files, 20:06:07-20:06:46, as the editor came up.
  - 10 pre-imports during the pipeline, 20:11:13-20:17:49.
  - world 1.2: town-centre's import, then the level, to 20:20:42.
  - shots 1.0: 42 world views, 20:20:49-20:21:50.
  - afters 0.6: 25 cameras, 20:21:55-20:22:31.
  - #128's diagnostic 0.05; smoke walk 0.2 (149 of 150 m); quit, record and reports 0.1.
- PC at launch (20:05, `Win32_Process`): textures' `mutate.py` (from 19:57) and a 3-file pytest (20:04:59), and
  town's scratch script (20:04). Town's Blender preview had ended by 19:59. No other editor; the queue was empty.
- New bytes (#146):
  - buildings.glb and roads.glb in every region but forge-rise;
  - landmark roads in forge-rise, new-barn-lane, new-town, nursery-lane, ridgewood and town-centre;
  - town-centre's terrain.

  121 files as then. `imports: 31 imported, 175 reused`.
- Diff `reports\quick-e29ad25\` against 31b95c1's world shots: 1 of 42 over 1.0 %, world/hempstead--aerial 1.23 %.
  It is #128's streaming view: the far town is softer, and the band of crowns east of it is thinner. The rest are
  0.98 % or less, the aerials the highest (the markings on every road, and softness). This session came up
  **soft** (#128: Laplacian energy ratio to 31b95c1 median 1.55, 1.37-1.64, all 42 sharper then). The world diff
  is therefore soft against sharp. The pairs are like for like, because their befores and afters were both shot
  this session.
- Pairs, judged in each captions.txt, in `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\`:
  - `127-markings-e29ad25`: as meant. Centre lines read crisp at eye level, on grey and on the red High Street; the
    give-way pairs sit on each side road's approach half; the dashes run on across the town-centre/new-town seam.
    The auto tags say "no visible change": the quarter-size diff misses thin lines.
  - `143-road-edge-skirts-e29ad25`: as meant. 02: a 1.4 m gap in the carriageway edge's dark skirt line closed.
  - `145-street-slits-e29ad25`: nothing worse. No slit is visible before or after, even from 0.7 m, so the pairs
    cannot show the fix. 02 shows a diagonal boundary between two asphalt grain scales in both shots; it is not
    #145's.
  - `148-trade-shopfronts-e29ad25`: as meant. Shopfronts where houses' windows and doors were, and the flags run up
    to them; doors on Millets, Fuller & Scott and SETYRES. One note: a small grass wedge is left at a side road's
    corner where the new fill meets the footway (05).

## 2026-12-13 16:30-16:48, -Quick on 31b95c1 (town's #147 f923385 D147.1 and #97 d16f957 D97.1, textures' #127 step 3 621f7a8 D127.4, buildings' #41 44e9bc0 D41.2 + D41.3; docs since 9223d56): AUTOMATION PASS, QUICK-VERIFIED
- 17.6 min (18.6 on 73a3168): pipeline 14.1 (16:30:32-16:44:39; -Jobs 4, all 11 regions rebuilt for code, 13.5
  min, then world, surround and plan; town-centre 806 s the critical path, against 741 on 73a3168 and 607 on 18ef948;
  the others 27-285 s); befores 0.6 (23 cameras of four files, 16:31:04-16:31:40, as the editor came up) and 10
  pre-imports during the pipeline (16:33:58-16:39:25); world 1.2 (16:44:40-16:45:52: town-centre's import, then the
  level); shots 1.0 (42 world views); afters 0.5 (23 cameras); #128's diagnostic 0.05; smoke walk 0.2 (149 of 150 m);
  quit, record and reports 0.2.
- PC at launch (16:30, `Win32_Process`): town's full pytest (from 16:19), buildings' `vuckfield build town-centre`
  (16:21, gone by 16:33), textures' scratch script (16:20) and a `-k` pytest (16:30:11). Started during the run:
  buildings' scratch script (16:33:41), town's pytest of test_streets.py (16:35:35). No Blender, no other editor, the
  queue empty. Likely most of town-centre's +65 s over 73a3168's.
- New bytes (#146): budletts buildings, roads, trees.json; harlands roads; hempstead buildings, roads; new-town
  buildings, roads, trees.json; nursery-lane roads; ridgewood roads; ringles-cross buildings, roads, trees.json;
  town-centre buildings, roads, terrain, trees.json; west-park roads (133 files as then). forge-rise and new-barn-lane
  drew as before and were not imported again. `imports: 15 imported, 195 reused`.
- Diff `reports\quick-31b95c1\` against 9223d56's world shots: 1 of 42 over 1.0 %, world/hempstead--seam-west-
  framfield-road 7.11 % (#97: the pavement band gone before the terrace); next harlands--seam-north-hospital 0.34 %,
  the rest at most 0.04 %. A sharp session like 9223d56's (#128: Laplacian energy ratio median 1.000 over the 42
  views, 0.995-1.044), so the diff and the pairs are like for like.
- Pairs (`pairs\<file>-31b95c1\`), all as meant, captions judged. `97-framfield-terrace`: 01 grass from the road's
  edge to 177-181, no sawtooth; 04 the north pavement stops for the terrace; 02 it ends square against the bank, a thin
  dark line along the grass's road edge. `147-high-street-flags`: 01 the pavement before 188-196 High Street asphalt ->
  flags; 02 flags on both sides from 30 m; 04 The Highlands' corner; 05 the 1 m strip before Kams reads as a patch
  (the follow-up issue); 03 was flags already. `127-flags`: at full size the courses run with the kerb (01, 03), along
  each kerb at the corner (02) and on across the seam (05); 04 and 06 nothing to read. `41-one-side-trims`: 8 of 8
  trimmed as described; 07 The Oast House keeps its kiln; trees stand on freed ground (04, 08); roofs follow the
  trimmed outline (06 Monks Walk pitched -> flat, 05's rear flat). Prestart moved 3 cameras and kept 3 NOT CLEAR as
  given (#41 trim-873, -035, -399: a building 3-5 m short of the target); all shot and readable. Nothing failed or was
  retried.

## 2026-12-13 13:05-13:43, -Full on 9223d56 (the coordinator's 28c77ba: the uproject names UE 5.8, so a full; since 18ef948 only docs, D108.9 and D108.10's framework, #146's new-bytes line): AUTOMATION PASS
- 37.5 min (55.8 on 18ef948): pipeline 0.9 (nothing rebuilt: every region "as built"); befores none (no camera file
  due) and budletts pre-imported 13:05:40-13:06:26; levels + world 10.1 (17.8: 13:06:26-13:16:31, 139 imports in the
  phase, 0 stale import folders to delete, against 68 deletes taking 12.3 of 18ef948's 17.8: #149); shots 4.0 (102
  region shots 3.0, 42 world shots 1.0) and #128's diagnostic 0.05; walks 21.9 (40 region walks 11.5, 18 world walks
  8.9 + spawn, all at 5x, none retried); reports 0.3.
- PC at launch (13:05, `Win32_Process`): textures' `cap127s3.py` (from 12:54) and buildings' `tower_scan.py` (from
  13:04), single-process reads; no build, no pytest, no Blender, no other UnrealEditor; the queue empty.
- New bytes: #146's first real line, `new bytes since 18ef948: none (152 files as then)`, agrees with the snapshot
  way (`scratchpad\unreal-s18\bytes_read.py`: every region's files in the folders they had before the run, the import
  folders identical before and after) and with the build: one glb newer than 18ef948's run, `build/world/surround.glb`,
  rewritten by the run with the same bytes (a79bf3270d, its folder since 0e3a9b7). Nothing drawn changed. #146 closed.
- Diff `reports\full-9223d56\` against 18ef948: 3 of 144 views over 1.0 % (ringles-cross/overview 1.50 %, the woods
  denser; hempstead/manor-primary-school 1.24 %, fewer dark Lumen smudges on the school's wall; world/hempstead--aerial
  1.22 %, the far wood), median 0.23 %. All render state on identical bytes: this session came up dense, 18ef948's
  sparse. #128: the states are two sharpnesses, every view of this session 1.55x sharper (Laplacian energy, median;
  42 of 42 world views, every region view). Baseline now 9223d56 (dense).
- #128's diagnostic: a dense session; `r.Streaming.FullyLoadUsedTextures` (was 0, forced 1, set back 0) moved the
  view 0.01 %. Camera files: none due, no pairs.

## 2026-12-11 06:21-07:17, -Full on 18ef948 (textures' #127 step 2 dffcd9a D127.3, town's #142 aab1252 D142.1, buildings' D59.2 2eb6607..e4192e0; the unreal lane's #139, #138, s17 batch 48b4f57 with D136.1): AUTOMATION PASS
- 55.8 min (45.4 on 8c759dc): pipeline 10.7 (0.6; -Jobs 4, all 11 rebuilt for code and data, town-centre 607 s the
  critical path, the others 18-202 s); befores 0.3 (11 cameras of three files, during the editor's start) and 7
  pre-imports during the pipeline (06:26-06:32); levels + world 17.8 (10.2: 06:32:41-06:50:28, 139 imports, the
  levels 1.0-3.6 min apart, town-centre 3.6; roads.glb +34 % and three new photo sets; not split further); shots 4.0
  (12.6: 102 region shots at 0.5 + 0.5 s in 3.0, D136.1, against 11.6 at 2 + 4 s; 42 world shots in 1.0); afters 0.3
  (11 cameras) and #128's diagnostic 0.05; walks 21.9 (22.0: 40 region walks 11.5, 18 world walks 10.3, all at 5x,
  none retried); reports 0.6.
- PC at launch (06:21, `Win32_Process`): no Python job but the run's own (check_plan pipeline and its four builds
  from 06:21:41); no Blender; the queue empty after textures' push (06:21).
- New bytes, read against the import folders as they stood before the run (`scratchpad\unreal-s18\bytes_read.py`): every
  region's roads.glb and buildings.glb, 9 street landmarks (forge-rise 2, new-barn-lane 2, town-centre 2, new-town,
  nursery-lane, ridgewood) and town-centre's rail.glb (the footbridge decks); terrain, water and trees as before.
  `imports: 139 imported, 182 reused` says nothing on a full. The old world level's 481 LoadErrors (its regions'
  stale buildings folders already replaced) came before it was rebuilt: harmless.
- Diff `reports\full-18ef948\` against 8c759dc: 111 of 144 views over 1.0 %, the paving town-wide (#127 step 2) and
  #59, #106, #142 since. D136.1's first full: the 42 region views with a world twin changed no more than their
  twins (region minus world: median -0.27 points, region higher in 3, by at most 0.08), and the top flagged view
  without one (town-centre/holy-cross 20.6 %) is sharp flags turned asphalt. Baseline now 18ef948.
- #128's diagnostic: a sparse session (world/hempstead--aerial 1.34 % from 8c759dc's dense, 0.20 % from the sparse
  quicks 73a3168 and 07b7e03). Forcing `r.Streaming.FullyLoadUsedTextures` (was 0, forced 1, set back 0) raised the
  streamed textures from 10.8 MB to 832.9 MB, and the shot moved 0.00 %: texture mips are not the cause.
- #139: all 11 cameras placed at prestart (no late one needed), all three files done. #138: 0 meshes lost colour in
  72 files (11 levels and the world).
- Pairs, all as meant (captions judged): `127-paving-18ef948\` (03 the residential footway asphalt with a drawn kerb,
  joints and a clean top edge at full size; 01, 02 the High Street's 450 mm flags; 04 the footbridge deck asphalt, its
  near approach a gravel path; 05, 06 the country path pale earth and gravel, no repeat); `142-strips-18ef948\` (mixed
  with #127's materials: 02 the 1.7 m strip of flags drawn as its pavement's asphalt and kerb; 01 the outline as
  before); `59-sawmill-close-18ef948\` (01 and 02 two storeys under gables, 03 the close at one height). Landmark
  roads' red is #27's highlight, as before.

## 2026-12-11 03:33-03:52, -Quick on 73a3168 (buildings' #59 fa6d41a..dd94cef D59.1, textures' #106 045b912 D106.1, town's #127 step 2 cb9505d D127.2; #139, #138): AUTOMATION PASS, QUICK-VERIFIED
- 18.6 min (14.2 on 07b7e03): pipeline 13.1 (11.2; -Jobs 4, all 11 regions rebuilt for code and data, 12.4 min,
  then world and surround 0.7; town-centre 741 s (640), the critical path; the other ten 28-214 s); befores 0.4
  (14 cameras of three files) and 9 pre-imports during it; world 3.0 (1.2: town-centre's import, then the level; the
  plan imported all 11 regions again, the Unreal side having changed since 8c759dc); shots 1.0 (42 world views);
  afters 0.6 (25 cameras); smoke walk 0.2 (149 of 150 m); quit, record and reports 0.4.
- PC at launch (03:33): textures' preview build `pv127_build.py` of town-centre, nursery-lane and ringles-cross
  (from 03:24), likely part of town-centre's 741 s. No Blender, no other editor. No lane held a push turn.
- `imports: 139 imported, 56 reused` is no byte check here (unreal/ changed: everything imported again). Read by
  import folder instead (named by the file's SHA-1, created in this run or not): in every region roads.glb (#127 step
  2) and buildings.glb (#59, #106) were new bytes; every other file (terrain, water, rail, landmarks, trees) as before.
- Diff `reports\quick-73a3168\` against 07b7e03's world shots: 0 of 42 over 1.0 %, max 0.01 % (ridgewood--aerial).
  A sparse session again (#128): hempstead--aerial 1.09 % against the full on 8c759dc (dense), as 07b7e03's was.
- #139, first on a real check: `32-budletts-join/b32-east-edge` was placed after the pipeline (NOT CLEAR as placed:
  the line meets its own target's facade 2.7 m short) and shot as an after with no before; the file is recorded done.
  #138: the vertex-colour check 0 in all 11 regions (every manifest file, roads.glb coloured in part).
- Pairs, all as meant: `59-trefoil-shells-73a3168\` (14.5-29.0 %: 53 and 55 a white semi of two gables, D76's
  render; 18 and 20 two storeys; the flats at 23-33 and 35-51 three storeys under slate); `106-courses-73a3168\`
  (10.1-36.4 %: the seam down each party wall gone, courses straight across); `127-paved-by-73a3168\` (0.01-0.09 %,
  no visible change); `32-budletts-join-73a3168\` (afters only news: 11 east-edge). Nothing failed or was retried.
- After it, in the same slot: #136's measurement `experiments\settle-136-forge-rise\` (03:52-03:55, 33 shots): see
  #136.

## 2026-12-11 01:50-02:04, -Quick on 07b7e03 (town's #101 + #137 bea8291 D101.1): AUTOMATION PASS, QUICK-VERIFIED
- 14.2 min (9.8 on f060dfb): pipeline 11.2 (7.7; -Jobs 4, all 11 regions rebuilt for #101's code, 10.7 min, then
  world and surround 0.5; region seconds 1788 against 1530 (1.17x); town-centre 640 s (428), the critical path;
  befores 0.2 (101-bend-wedges' 8) and 10 pre-imports during it); world 1.2 (town-centre's import, then the level);
  shots 1.0 (42 world views); afters 0.5 (18 cameras); smoke walk 0.1 (149 of 150 m).
- PC at launch (01:50): town's full pytest (from 01:41, gone by 02:01) and textures' capture scripts; buildings
  waited in pushq.py, idle. No Blender. Both ran through part of the pipeline step: likely its 1.17x.
- 14 glbs imported, 192 reused: #101 changed the roads of 9 regions (forge-rise and new-barn-lane none).
- Diff `reports\quick-07b7e03\` against the full's shots: 1 of 42 world views over 1.0 %: hempstead--aerial 1.09 %,
  the far wood sparse again (#128: dense in the full); next new-town--aerial 0.96 %.
- Pairs: `101-bend-wedges-07b7e03\`, all 8 as meant: each changed only at its bend (0.2-0.8 % of the frame, under
  the flag), the paving carried round the outside where grass or a notch between block ends showed (03 Castle Rise,
  01 Mallard Drive, 06 Markland Way, 02 from 14 m up). `32-budletts-join-07b7e03\` shot again (#139), afters within
  0.14-0.62 % of the full's. Nothing failed or was retried.
- After it, in the same slot: #128's experiment `experiments\stream-128\` (02:04-02:09, 30 shots): see #128 and the
  lessons (Unreal, 2026-12-11).

## 2026-12-11 00:24-01:10, -Full on 8c759dc (budletts in the world f35d3fc D32.2, #127 step 1 ba8671f D127.1, #131 1421cc6 + 47aef67 D131.1, #125 D125.1, D108.7; docs since f060dfb): AUTOMATION PASS
- 45.4 min (55.4 on b1741ff): pipeline 0.6 (14.8; every region "as built" by D108.7's records, so nothing rebuilt;
  the world joined again and the surround rebuilt to the same bytes: its import folder a79bf3270d is 0e3a9b7's);
  befores 0.0 (32-budletts-join's kept from 0e3a9b7's run); editor start 0.2; levels + world 10.2 (6.6: 11 levels
  and the world, 139 imports, all after the pipeline, where b1741ff's overlapped 7 imports with its 14.8-min
  pipeline); shots 12.6 (12.5: 102 region shots at 2 + 4 s in 11.6, 42 world shots in 1.0); afters 0.3 (10
  cameras); walks 22.0 (20.9: 40 region walks 11.7, 18 world walks 10.3, all at 5x, none retried); reports 0.5.
- PC: no other Python job at launch (00:24, `Win32_Process`); no Blender; the other lanes held off by the brief.
- The same drawn bytes as f060dfb's quick: no glb in `build/regions` newer than that run; `imports: 139 imported,
  141 reused` says nothing here (a full imports every region afresh). First full check of budletts in the world:
  its level (8 shots, 2 walks) and the world walk ringles-cross-to-five-ash-down, PASS 1368.8 of 1372.9 m, max
  1.95 m off route. World level: 11 regions, 42 of 42 viewpoints, 18 of 18 world walks.
- Diff `reports\full-8c759dc\` against b1741ff: 34 of 140 views over 1.0 % (budletts' 4 world views are new): 28
  #127's tarmac (road views and aerials: harlands seam-west-mallard 14.0 % world, 13.8 % region; nursery-lane
  eastbourne-road 13.0 %; west-park bellbrook 11.9 %); 3 budletts' own level since D32.2 moved its box east
  (overview 28.4 %, seam-south-coopers-green-road 24.5 %, seam-south-london-road 8.4 %); 3 render state on unchanged
  bytes: hempstead/manor-primary-school 1.22 % (b1741ff's shot had black smudges on the school's walls, gone now;
  its landmark glb 67c2aa2f70 is unchanged since 2026-12-09), ridgewood/ridgewood-stream 1.02 % (crown shimmer),
  world/hempstead--aerial 1.17 % (the far town's tarmac and the far wood, #128). Baseline now 8c759dc.
- Pairs: `32-budletts-join-8c759dc\`, shot a third time only because `b32-east-edge` keeps the file due: it is still
  unshot (prestart places cameras on the build before the pipeline; #139 is the fix). The afters match 0e3a9b7's
  within 0.09-0.11 % and f060dfb's within 0.15-0.63 %. Nothing failed or was retried. The script printed a phantom
  `cameras  before: 0 of 1 shot` (no befores shot: build_headless.ps1 lists a missing key; fixed with #139).

## 2026-12-10 18:59-19:09, -Quick on f060dfb (#131 1421cc6 + 47aef67 D131.1, #125 D125.1, D108.7): AUTOMATION PASS, QUICK-VERIFIED
- 9.8 min (16.3 on 0e3a9b7): pipeline 7.7 (14.0; -Jobs 4, all 11 regions rebuilt once for code (D108.7's records),
  7.2 min (13.3), then world and surround 0.5; town-centre 428 s (729); befores 0.0 (2 cameras) and 11 pre-imports
  during it); world 0.3 (0.4); shots 1.0 (1.0); afters 0.3 (0.4); smoke walk 0.2 (0.2); quit 0.1.
- The first check with #125's texture cache, cold in this worktree: `build\textures` was made 19:00:58-19:02:28 (108
  maps, 26.8 MB) by the four builds that started first, and the seven started later reused it. Region seconds 1530
  against 2987 (0.51x). The first four ran 1.4-1.7x faster than last quick (town-centre 428 s, 729; hempstead 201,
  315; ringles-cross 206, 328; west-park 201, 289); the later seven 2.0-5.7x (forge-rise 15, 85; new-barn-lane 33,
  157; nursery-lane 56, 183; ridgewood 61, 192). The PC was quieter too: only the coordinator's
  `pytest tests/test_pipeline.py` (18:58:40, gone by 19:11), against 7 builds at once at 0e3a9b7's peak.
- Nothing drawn changed but #131: 1 glb imported again (town-centre's buildings), 210 reused byte for byte, so
  #125 and D108.7 changed no glb. World level: 11 regions, 42 of 42 viewpoints; smoke walk 149 of 150 m.
- Diff `reports\quick-f060dfb\`: 1 of 42 world views over 1.0 %: hempstead--aerial 1.06 %, the far wood on the
  town's edge. Same build bytes there, so not this change: across four sessions that wood is sparse and brown in two
  (b1741ff's full, this one) and dense and green in two (the b1741ff cold session, 0e3a9b7's quick); #128, sheet
  `experiments\noise-128-far-wood\`. Next highest 0.93 % (new-town aerial).
- Pairs: `131-walled-doors-f060dfb\` (01 the east wall: door with fanlight, a landing and one step, a ground-floor
  window beside it, where the ground floor was blank; 02 the north wall: a window where #91's door was, in the
  row). Both read as meant. `32-budletts-join-f060dfb\` was shot again only because `b32-east-edge` keeps the file due
  (#139); its afters match 0e3a9b7's within 0.15-0.67 %. Nothing failed or was retried.

## 2026-12-10 17:11-17:27, -Quick on 0e3a9b7 (#32 budletts join f35d3fc D32.2, #127 step 1 ba8671f D127.1, #124, #133): AUTOMATION PASS, QUICK-VERIFIED
- 16.3 min (16.7 on 351174a): pipeline 14.0 (10.8; -Jobs 4, all 11 regions rebuilt for code and data, 13.3 min, then
  world and surround 0.7; town-centre 729 s (615); befores 0.5 and 11 pre-imports during it); world 0.4 (0.5); shots
  1.0 (4.4: 42 world views at 0.5 + 0.5 s, D121.1); afters 0.4 (0.5); smoke walk 0.2 (0.2); quit 0.3.
- The pipeline shared the PC: the buildings lane's `build changed --jobs 3` (town-centre, new-town, budletts) and the
  town lane's mutate.py + pytest ran through it (17:11-17:25), so 7 region builds at once at the peak; region times
  1.1-1.4x the last quick's (harlands 282 s, 225; west-park 289, 250; hempstead 315, 209).
- World level: 11 regions in place, budletts' first time; 42 of 42 viewpoints; smoke walk nursery-lane-to-london-road
  149 of 150 m; 19 imports, 192 reused; surround 156,252 triangles. The join's world walk is NOT walked (a quick walks
  only the smoke walk): the next -Full.
- Diff `reports\quick-0e3a9b7\`: 12 of 38 world views over 1.0 %, every one a road view or aerial: the tarmac
  (harlands mallard 14.0 %, ridgewood new-road 6.1 %, hempstead framfield 4.0 %). The 4 new views are budletts'.
- Pairs: `127-tarmac-0e3a9b7\` (04 Sand Ridge, 02 Hunters Way: sunlit road luma 98 -> 124, 110 -> 132, neutral grey,
  fine chippings; 06 no tiling from 150 m; 07 platform one grey), `32-budletts-join-0e3a9b7\` (01 and 02 the seams
  carry on unbroken; 06 the holloway; 10 Thimble Cottage on its ground from past the edge, CHECK: a lip at the
  region's edge above the surround; 04 CHECK: camera 6.8 m from the hall's wall).
- Not shot: `b32-east-edge` (prestart resolved it on the build before the pipeline, which had no ground there; #139),
  so 32-budletts-join is not recorded done and the next check shoots it again. Nothing failed or was retried.

## 2026-12-10 14:42-15:37, -Full on b1741ff (#121 D121.1/2, #122 D122.1, #105 D105.1, #107 D107.1, #123, #41; budletts): AUTOMATION PASS
- 55.4 min (60.9 on 2fedd7e): pipeline 14.8 (-Jobs 4: 11 regions rebuilt once, none had a D108.2 record; town-centre
  830 s; world and surround rejoined; befores 0.8 and 7 pre-imports during it); levels + world 6.6 (5.0; 11 levels,
  139 imports); shots 12.5 (16.7; 102 region shots at 2 + 4 s ~6.4 s each, 38 world shots in 0.9 at 0.5 + 0.5 s);
  afters 0.5 (3.3); walks 20.9 (19.9; 56 walks, budletts' 2 new, all at 5x, none retried).
- 11 region levels (budletts' first, `L_budletts`: 8 shots, 2 walks; not in the world yet), world 38 of 38 views, 17
  world walks. #122: every region now has its record and reads current (`inputs.stale` empty for all 11); the
  surround was rebuilt by the run (14:56, 140,190 triangles), so it carries #107's grass mean.
- Diff `reports\full-b1741ff\`: 27 of 132 views over 1.0 %, every one #107 (woods' floors: tree belts grass, litter
  warmer and orange where sunlit) or #105 (doors); world views (0.5 + 0.5 s) median 0.055 %, region views (2 + 4 s)
  0.05 %; each world view over 1 % matches its region twin to 0.01 %. No world view darker or blurred: #121 holds.
  D121.2's river views (bridge-side 3.8 %, river-uck 20.3 %) changed with #107's banks, so they say nothing of noise.
  Baseline now b1741ff.
- Pairs: `105-door-ties-b1741ff\` (01 New Town's gable, 07 Ridgewood, 02; 09 CHECK: that wall's ground floor is now
  blank), `107-woods-floor-b1741ff\` (01 Boothland's floor brown not black, 04 River Uck's bank green; 05 and 07
  CHECK: sunlit litter reads orange, the textures lane's question).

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
