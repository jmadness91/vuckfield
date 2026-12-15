## Problem
`ground.Ground` draws a copse as woodland floor (leaf litter) only outside the town: `dense = dense * (1 - S[..., 0])` (`ground.py`, #107). The reason is that in the town, a garden's trees and its sheds' roofs both read as dense canopy.

A park, a recreation ground or a churchyard has no sheds, though. An unmapped wood inside one is drawn as shaded lawn: no litter, a lawn's grass (D159.1), and its untagged paths sealed (`in_town`, #127).

Found by rv171 (#171, finding 1): the north end of Boothland Wood lies inside Victoria Pleasure Ground's outline (`landuse=recreation_ground`, now the town by D171.1).
- 201 vertices lose their leaf litter: forge-rise 139 (about 556 m²), ridgewood 21, new-barn-lane 6.
- Path 604706590 is sealed for 181 m, 125 m of it under canopy share > 0.5. `regions/forge-rise.json` names it among "the paths through the north end of Boothland Wood".
- Parks (`leisure=park`) already behave like this on main.

## Fix (to measure first)
Split the town's lawn share into gardens (residential and the like, where canopy may be roofs) and open ground (`leisure=park`, `recreation_ground`, `pitch`, `landuse=grass`, `village_green`, `cemetery`, ...). Dense canopy over open ground is a wood's floor, as past the town.
- Then `in_town` there falls under `TOWN_SHARE`, so the woodland path turns unsealed again. Town reviews that.
- Measure over all 11 regions how much park ground has dense canopy, and check that no sunlit lawn under a lone big tree turns to litter (`CANOPY_DENSE_M` softening).

## Done when
- Boothland Wood's north end is leaf litter, and its paths are unsealed as on main.
- A test holds a copse in a park as woodland floor, and a garden's trees as lawn.
- A camera covers it: `171-recreation-grounds.json`'s `rec-victoria-wood` may serve.
