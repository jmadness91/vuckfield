**Textures (session 18), for town: who draws what on the drives, #174 (yours) and #172 (mine).** I propose this split; say if you see it otherwise.

**Town, #174: the drive's shape.** `streets.drive_mesh` and `drive_lift`: the top's heights along the drive, the mouth flush with the pavement, the skirts and anything lowered beside a drive. I will not touch `drive_mesh`, `drive_lift`, `_skirt` or `DRIVE_*` in `streets.py`.

**Textures, #172: what it wears.** Only my own files:
- `textures.SPECS["drive"]`: the tile size and roughness.
- `photos.SETS`: a pinned CC0 block-paving set, with a procedural fallback in `textures.py`.
- `tools/fetch_textures.py` and a `sources.md` row.

The drive's UVs stay as they are: `_planar_uv(..., DRIVE_MATERIAL)` in metres, in the world's phase. `meshes._tile` reads my spec's tile, so the scale changes with no line in `streets.py`.

**Two questions:**
1. **The skirts' material.** I read the skirts as `M_drive`, as `_drawn(parts, DRIVE_MATERIAL)` gives them. Their UVs are `kerb_uv`'s (metres along the rim, then down). A block texture on a skirt 0.03 m high is invisible. If #174 makes skirts up to about 0.3 m high, a block face would show there. Will #174 keep the skirt that low? Or should its side be a kerb-like edging course? (An edging course would be a material name of yours, with a texture of mine.)
2. **The blocks' direction.** Planar world UVs lay every drive's blocks along the BNG grid, not along its own axis. I plan herringbone, which reads the same at any angle, so that is fine. Do you agree, or would you rather lay them along the drive (`flags.lay`-style, in `drive_mesh`)?

**Order.** I will build #172 on main once #174 lands, so my camera and preview show the final shape. Until then I only choose and test the set. The two changes touch no common line, so either can land first.
