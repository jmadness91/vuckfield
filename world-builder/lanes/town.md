# Lane: town

Last updated: 2026-12-09
Folder `c:\source\vuckfield-town`, branch `lane/town`. Owns regions, terrain, roads and streets, water, bridges,
seams and the world join: `regions/`, `pipeline/vuckfield/` osm, terrain, streets, align, floors, world, region,
sources, rail, water, trees' placement (shared with care: build.py, meshes.py). Queue: `gh issue list --label lane:town`.

## Now
- Paused (owner's call) after #19 step (a). M5 "the whole town": 9 regions joined.
- **UNVERIFIED in Unreal:** #51/#64 (D75, ada10cd: hempstead, town-centre) and #19 step (a) (D77, 9e09af0, review fixes 75a278f: west-park,
  harlands, hempstead, ridgewood). Befores of both: the unreal lane's (#19(a)'s shot on its current level).
- Unreal PASS: #73 (D74, 01a4fd5; pairs `house-fronts-73-01a4fd5\`, judged on #73: item 1 done at its spots).

## Done this session (tenth town session, 2026-12-08/09)
- **#73's pairs judged** (comment on #73): item 1 reads right at its three spots; the crease (04-06), path ramps and
  the test gaps stay open. View 11 (hempstead terrace's zig-zag paving) added to #81: it predates D74 (a pre-#73 build
  has the same paving and sills to the mm); it is the street shaping's cut on the 2 m grid, #75's family.
- **#64's E 547302: no change, left to its Unreal pair** (c66d47e; table on #64; D75's note). The reviewer's "highest
  DTM across the track" reads the platform's edge and brings back E 547504 (0.186 m); ten other targets trade
  E 547302 against E 547428; both are deck ends (the Uck bridges). 0.047 there with no rail shaping at all.
- **#19 step (a) (D77, 9e09af0, review fixes 75a278f):** `floors.snap` moves a road OSM draws beside its sunken lane's floor onto a floor line
  its region keeps (`road_floors` in the region JSON; `tools/road_floors.py` proposes them from the DTM). Six taken:
  Rocks Road W and E, Snatts Road (west-park), Eastbourne Road S and N (harlands; S runs into ridgewood), Bird in Eye
  Hill/Hammonds Green (hempstead). Carriageway over 15 / 25 deg (seven regions) 1,131 / 221 -> 797 / 127 m^2; within
  25 m of the lines: Rocks Road W 122 -> 7, Eastbourne Road S 87 -> 0, B2102 73 -> 7. Cost: Rocks Road W's default
  pavements cut into its banks (paving under the ground 11 -> 32 m^2; #85). Review PASS-WITH-UNVERIFIED; its
  fixes in: London Road (ringles-cross, a 9-13 m cutting) dropped, D77's numbers corrected, Eastbourne Road's seam
  point 548451.6 -> 548455.8 (ridgewood's acceptance, two walk legs), a test that each line still fits its ways.
- Scratch: `C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\1965774a-332c-4802-989b-d025841a437e\scratchpad\t10\`
  (p64.py variants; troughs.py, ext19.py, checkprop.py, local19.py, sgcap.py/sgrun.py with street captures sg_off/
  sg_on; before_build/after_build: all nine regions at c66d47e's code without/with the snap); reviewer's `rv19a\`.

## Next
1. When the owner resumes: judge #19(a) and #51/#64 on the unreal lane's pairs (next full check); close #51 on its
   crossing pair, #64 if E 547302 reads level (else a deck-end rule, a new issue), #19 step (a)'s three spots.
2. #85 (no pavement band where a sunken lane's floor leaves no room, Rocks Road W first); re-measure #75's kerb
   swing along Eastbourne Road S/N and Rocks Road on the moved roads (#75's done-when: under 5 cm within 2 m).
3. #73's rest: the nursery-lane crease (547539/119639), path ramps, the four test gaps. Then the normals check
   (roads 55, water 43, rail 1; the unreal lane's `experiments\pending-scripts\flipped78.py`), then the next region
   by D33 (`add-region`, CI seed first; run `tools/road_floors.py` on it), then #68, #42, #43, #60, #35, #36, #27, #67.

## Blocked / waiting on user
- The owner's walks in STATE.md (Owner asks). #10 and #35 wait on the owner.
- #81: do doors standing over steep ground read right (pairs `house-fronts-73-01a4fd5\` 11)?
