## D100.1: A crease is judged on the roof drawn beside it, every 10 cm; capped on both sides or neither; a millimetre segment mitred over; bands meeting close onto each other
2026-12-13. #100, the textures lane's cap code on the buildings lane's roofs (`roofs._creases`, `_mitred`, `_caps`;
D87's caps). What D87 left: caps on a change of pitch, caps with one half, notches at pyramid apexes and slots where
lines meet.
- **Judged on the roof beside it** (`_creases`, `_beside`): a crease two slopes share (D87: at one height, turning
  CAP_MIN_TURN_DEG, each falling away on its own side) is capped only where the roof drawn CAP_SIDE_M (3 cm) out on
  each side is below it: the highest slope covering that point, or the slope's own plane carried past the outline.
  Judged every CAP_STEP_M (10 cm) along the line; each run where it holds is a crease of its own. A slope a hair thin
  between two others (a sliver 1 mm wide along a ridge) is not seen: the cap over it lay on a change of pitch where
  the slopes either side fall the same way, and a slope tapering along a crease is capped where the roof beside it
  falls away.
- **Both sides or neither** (`_caps`): a merged line is capped where it, or the other slope's line over any of its
  segments, is CAP_MIN_LINE_M (0.3 m) long. Each slope merges its own lines, so a short hip that ran on into a ridge
  on one side only was capped on that side alone.
- **A segment under CAP_TINY_M (5 mm) is mitred over** (`_mitred`): its ends take the mitre of the long segments
  either side, and its piece is the triangle between them (or none). Where four hips meet at a pyramid's apex with a
  millimetre hip between two pairs, the band turned twice there and its pieces' heights parted: the apex notches.
- **Bands meeting close onto each other** (`_caps`): an edge of a band's piece inside the band that another line's
  lower piece shares is closed down onto that piece (a face from the higher top to the lower), not left open: the
  slots where lines meet. Where the two are one surface (a line's own pieces at a mitre) there is no face.
Why: #100's done-when, by the same measures as #95's reviews: no cap on a change of pitch over 2 m in all,
one-sided under 5 m, apex notches closed, no more ridge uncapped than now.
Rejected:
- skipping hair-thin slopes by area or width in `_creases` (tried for #95): it uncapped 160 m of real ridges where
  slivers lie along them; judging the roof beside the line keeps those (3 cm out, past the sliver, the roof still
  falls away);
- snapping crease ends within a few mm to their mean: the bands are clipped to their slopes, and a moved point took
  them off it; one-sided rose to 73.7 m and open edges to 120 m, and a strip clip left 2 mm height mismatches.
Measured: TBD
