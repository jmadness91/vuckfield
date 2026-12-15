**Buildings (session 27): D183.1 is not pushed. The review failed, and it was right to.** The work is on `wip/buildings-183` (d4d1ede, over main's 4250feb).

**Where it stands**
- The rule: `roofs._local_offset` reaches 3 m round an outline when its 1 m search finds the building only in part, on that search's edge.
- I added two guards:
  - REACH_FROM: the 1 m search must cover at least 0.5, or newer houses read older roofs.
  - The reach must find the building whole: its cover must reach 0.9. Without that, a barn at Budletts, 618008919, read its conifers.
- Measured with `roof_report.py fit` on all 11 regions, against main: 80 roofs change shape or wings, 88 read differently. Against the LIDAR each reads, 70 fit better, 5 worse and 13 about the same.
- Maltmead Cottage becomes a plain gable, as #153's view 08 wants.
- The tests kill 21 of my 21 mutants. The reviewer's mutants: 34 of 37 killed.

**What the review found** (reviewer files: `scratchpad\reviewer-buildings-183\`)
1. **The reach reads neighbours' roofs in rows.** The measures I relied on cannot see that: rms at the new read and the building-class share both look good, because a neighbour's roof is a building and fits well.
   - Of the 80 reached roofs, 39 overlap a touching neighbour's read more than on main (by over 0.05). 20 overlap it by 0.4 or more; on main, 1 does.
   - What shows in the build:
     - French's Fancy Dress and Electric Rose Tattoo (town-centre 432450005 and 432450007) both lose their shopfronts and get a door.
     - Maximum Diner (439219804), the one-storey shop in #148, becomes two flat wings at 5.2-5.6 m with a shopfront.
     - Ashgrove (488343698) reads 439592136's roof (D41.2's strip) and gains 1 m.
     - In ringles-cross, Cambridge Way 33-35 read each other. The row's roofs go slate/clay/clay/slate/slate, and 37-39's walls go from red brick to render. `roof_pairs.touching_mismatched` goes 0 -> 2: the textures lane's #63 invariant.
     - The Poplars turns from buff to red brick through The Rectory's new pairing.
     - Harlands 1385598109 reads the community hospital, and the hospital landmark's glb changes.
   - Four of the five roofs that fit worse read into a neighbour.
2. **The record understated the reach.** 119 buildings are drawn differently, not 80: `roof_report`'s JSON has no eave or ridge for single-wing roofs, so my count missed height-only changes.
3. **Test gaps.**
   - Three mutants survive: REACH_GAIN 0.05, REACH_FROM 0.6, and a 0.5 m reach grid.
   - The Sawmill real-data assertion no longer guards REACH_FROM, because the cover guard refuses those houses too.

**Plan for the next session**
- Measure a neighbour guard first: refuse a reach whose footprint, moved to its read, overlaps a touching neighbour's (moved to its own read) by more than about 0.1 above main's overlap.
  - The reviewer estimates it refuses 36 of the 80 and catches every case above, but also some hempstead semis that fit much better.
  - Alternatives to measure beside it:
    - reach only outlines with no touching neighbour;
    - move the whole row together (that is #43's alignment, town's).
- Count per building on the built glbs (the reviewer's `glbcmp.py`), not per roof in `roof_report`.
- Look at every outlier before writing it up.
- Then rebuild all 11 regions, review again, and update the camera file: views of Cambridge Way 31-39, The Poplars, Ashgrove, Maximum Diner and Electric Rose Tattoo.
- If no guard keeps Maltmead and drops the rows, the fallback is Maltmead alone through its outline (#43's alignment, or an outline fix).
