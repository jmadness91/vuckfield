# Vuckfield state

Last updated: 2026-12-09

Shared index (D31). Four lanes (D70) build in parallel, one Claude Code session each in its own worktree; each lane's
own state (Now / Done / Next / Blocked) is in `world-builder/lanes/<lane>.md`, printed at session start with this
file. The backlog is GitHub Issues (D32): `gh issue list --label lane:<lane>`; issue #N is old backlog item N.

## Now
- Milestones: **M1** "looks like Ridgewood" (built; exit test #13 is the owner's) and **M5** "the whole town" (#32;
  10 regions, the rest in the order D33 sets, edges off buildings, D40; a region's CI seed goes out before it).
- World: `nursery-lane` (Ridgewood), `new-town`, `town-centre`, `harlands` (Ridgewood east), `west-park`,
  `ringles-cross` (north of the centre, 581a186), `hempstead` (east of the centre, c33a44d; Unreal PASS on 7a8b4ef),
  `ridgewood` (Ridgewood south of N 119500; Unreal PASS on 4bc4d60), `new-barn-lane` (Ridgewood west of Lewes Road,
  bfc138a; Unreal PASS on bfc138a), `forge-rise` (the interior hole, a0e3314; Unreal PASS on 57152eb) joined in `L_uckfield` (D20). Play starts on Nursery Lane. Direction (D15): realistic town first; people deferred (#22). Claude builds all Unreal-side work.
- History before the lanes (2026-12-07): git log and decisions D1-D30.

## Lanes
| Lane | Folder (branch) | Owns | State |
|---|---|---|---|
| `town` | `c:\source\vuckfield-town` (`lane/town`) | Regions, terrain, roads, streets, water, bridges, seams, world join | `lanes/town.md` |
| `buildings` | `c:\source\vuckfield-buildings` (`lane/buildings`) | Building geometry: roofs, facades, doors | `lanes/buildings.md` |
| `unreal` | `c:\source\vuckfield-unreal` (`lane/unreal`) | `unreal/`; runs the Unreal check for every lane | `lanes/unreal.md` |
| `textures` | `c:\source\vuckfield-textures` (`lane/textures`) | Surface textures and which surface gets which (D70) | `lanes/textures.md` |

Rules: touch only your lane file (this file: the milestone line, your own owner asks; the unreal lane the Unreal
check). Rebase on `origin/main` before every push; push with `git push origin HEAD:main`. Set up or re-create a
lane with `world-builder\new_lane.ps1 <lane>`; keep `c:\source\vuckfield`, it holds the shared `data/cache`.

## Unreal check
Updated by the unreal lane after each run of `unreal\Scripts\build_headless.ps1`. Each run says which regions it
re-checked in Unreal and which it carried over, and from which commit.
- Last run: 2026-12-09 20:48-21:50 on e72882f (town's #75 D85; buildings' #94 D86; textures' #95 D87 roofs): **AUTOMATION
  PASS**. 10 regions re-checked, none carried; the map check clean on the new roof materials and caps. World 38/38
  viewpoints, 17/17 walks, all as on 57152eb. 62.4 min (pipeline 10.5, Unreal 51.9: region import and verify 16.4,
  new roof maps). Before it 57152eb PASS (bounds fix, #91; 5886c88's set; forge-close 0.3 cm off its box).
- Earlier, all PASS (detail, walk lengths, pairs: this file at 0eb56c7, 1207d0c, c404b21, 7883952, d01a57c, fdcedaa,
  ce13b32, 3e48499, 6556749; `unreal\Saved\Vuckfield\verified.json`): 57152eb, 946da0e, d01a57c, 3069c77 (full),
  01a4fd5, bfc138a, f13abb8, ba08aa9, 5956fe6, b5f391e (D57's first partial), bf47b2e, c9b74c2, 1b8bfac, c40c3b4 (full),
  20cd5dd (full), 2db228e, a8ffb03, 4bc4d60, f427253, 7a8b4ef, 33479c1, 29615e0, 316b726, c309a4b, 27273e0, 5db6a4a,
  0958504, 44cd7b0, 253f1a9.
  Unverified: the world spawn check with no world walk due. In no viewpoint: Buckswood Grange, way 424171404 (#18).
- **Main is verified up to e72882f** (#75, #94, #95 and all before); UNVERIFIED after it: town's #89 (D88, 3164c6d).
  Next check full after 23:43 (D57); #102 (full-precision UVs) and #103 (check tiers) are the next unreal session's.

## Owner asks
- **Your eye** (only you know Uckfield): press Play, walk north from Nursery Lane through New Town to the High
  Street. Does it read as Uckfield? Seams, pavements, doors, roofs right? Walking speed, eye height, mouse feel?
- Town: new regions, all Unreal PASS: `harlands` (Eastbourne Road to the hospital), `ringles-cross` (London Road to
  the Ringles Cross pub, Manor Park), `hempstead` (Downsview Crescent to the water tower; the railway over the Uck),
  `ridgewood` (The Highlands down Lewes Road to Hereford Way; New Road to the village hall), `new-barn-lane` (New
  Barn Lane, Sand Ridge, the farm drive, Wheatsheaf Avenue; PASS on bfc138a). Do they read as Uckfield?
- Town (Unreal PASS): #10 the station platform, the pub view (#46; `town-checklist-20cd5dd\`). Read right on their
  pairs (lane's judgment): ground raised against house fronts (#73, D74, `house-fronts-73-01a4fd5\`); Hempstead Lane up
  to the rails, the station track level (#51, #64 closed, D75); roads on their sunken lanes' floors (#19 step (a), D77,
  `roads-19a-d01a57c\`; #19 open for the town-wide offset). Paths stay at 1:1 (#65).
- Town: no pavement along the six sunken lanes (#85, D78; PASS). `forge-rise` (region 10) and #75's deeper street cut
  (D85) PASS on 57152eb / e72882f. UNVERIFIED: #89, pavement ends ramp down to the road (D88, 3164c6d; Blender
  `c:\source\vuckfield-town\previews\e89\after\pairs\`). **Is there a pavement on Eastbourne Road S (548338-548484/
  119584-119476)?** #85 dropped both. **#42: six bridges' pavements lie on the ground beside the deck: on the deck,
  or none?** #88 step 2 (ground cut back from uphill walls) waits on your look at the blank uphill walls.
- Buildings (Unreal PASS, looks yours): #41 the Swindells row; #63 semis one colour; #61 52 New Town's hip; #55 fewer
  ledges, #52, #53 Holy Cross's spire; #69 seam semis one material (`roofs-71-69-f13abb8\`); #72 floored eaves keep the
  ridge, #74 run-on gables (`roofs-72-74-01a4fd5\`); #78 (`walls-78-d01a57c\`); #79 catslides (D79, `roofs-79-946da0e\`);
  #81 front steps (D80, `steps-81-946da0e\`; 03: 5 flights capped at 8 risers down a bank end in a block: keep, or run
  on to the ground?). Answered 2026-12-09: The Highlands is the pub (#8), Lion Mews' sawtooth kept, Holy Cross on grass.
- Buildings, Unreal PASS on 57152eb: #92 steps on the drawn paving (D83, `landings-92-5886c88\`); #91 321 doors moved
  off party walls (D84, `doors-91-57152eb\`); #94 sills on the paving as drawn (D86; PASS e72882f, `sills-94-e72882f\`).
- Textures, Unreal PASS on e72882f: roofs (#95, D87, `roofs-95-e72882f\`): photographic clay, slate and felt, profiled
  sheet on low roofs of big buildings, ridge and hip caps. Walls batch 2 + #88 PASS (57152eb). Ridges on slate roofs:
  grey everywhere, or red on some? The thin shadow under tile-hanging: keep?
- #24: conifers are chosen by LIDAR crown density, not crown shape as its "Done when" said (D25). OK?
- Unreal (2026-12-08/09, newest), each with captions.txt, in `c:\source\vuckfield-unreal\unreal\Saved\Vuckfield\pairs\`:
  - e72882f: `kerbs-75-e72882f\` (06, 01, 02 kerbs level), `sills-94-e72882f\` (01), `roofs-95-e72882f\` (05, 06, 01);
  - Verified by 57152eb's PASS: `doors-91-57152eb\` (#91), `forge-rise-join-5886c88\` (01, 06, 07: region 10 fills
    the hole), `walls-80-83-84-5886c88\` (batch 2: 01, 04, 05, 10), `landings-92-5886c88\` (02, 04: no step in paving);
  - `steps-81-946da0e\` (01 hempstead's row on its own flights; 03 the 8-step flight ending in a block),
    `roofs-79-946da0e\` (03, 04 ledges gone), `pavements-85-946da0e\` (01 pavements end in a square cut; 08-10 the A22),
    `landings-92-946da0e\` (#92: the same camera twice, no flicker);
  - `roads-19a-d01a57c\` (#19 step (a); its banked pavements, 01-02, #85 took off) and `walls-78-d01a57c\` (#78);
  - `walls-76-3069c77\` (#76 photographic walls; 08-13 the clad houses: no seam every two storeys; #80 #83 #84 marked)
    and `crossing-station-51-64-3069c77\` (01: Hempstead Lane up to the rails; the station's hump shows in no view);
  - `house-fronts-73-01a4fd5\` (#73 D74: pavements along house fronts, doors on them; 07, 08, 10: a window head half in
    the ground below a raised floor, #82; 11: a door high over steep ground) and `roofs-72-74-01a4fd5\` (#72, #74);
  - `new-barn-lane-join-bfc138a\` (the join: Brome Grove's seam bank, 3 Shepherds Way's ledge, 30 Red Clover Road);
  - `roofs-71-69-f13abb8\` (#71, #69) and `roads-19-b95fe0b\` (#19 D66; 11-17 its worse spots, #73);
  - `roofs-55-52-53-c16837d\` (#55 ledges gone, #52 offset roofs, #53 Holy Cross's spire; 01: the garages' tall slope?);
  - `roofs-61-b5f391e\` (#61), `grading-d61-fa9beba\` (#65: 01 the footway, 1:1 or 1:2?), `semis-63-c9b74c2\` (#63);
  - `pavements-d58-1b8bfac\` (#40 Rocks Road, Snatts Road, flat streets) and `outlines-41-1b8bfac\` (the Swindells
    row): do they read right? `rail-d56-0c1cec9\`: the shoulders, the crossing, the platform's east end (raised).
  - `fog-off-d55-20cd5dd\` (#38; 08 #62), `buildings-d54-20cd5dd\`, `town-checklist-20cd5dd\` (#40, #49, #46, the Uck).
- Unreal (2026-12-07): `...\pairs\hempstead-join-7a8b4ef\` (seams; the flat green past the edge, #54: woods, fields
  or aerial imagery?); `ridgewood-join-4bc4d60\`; `buildings-d50-f427253\`; `station-and-outlines-29615e0\`;
  `ringles-cross-join\`; `owner-2026-12-07\` (walls in tree shade #29, 09; the land past the edge from the air #17, 05).
- #13 Street View at three viewpoints (M1 exit test); #22 what Vuckfield becomes. (Push: standing permission.)

## Known issues
All in GitHub Issues (`priority:p3` for the minor ones). How the world LOOKS is unverified until the owner has
walked it.
