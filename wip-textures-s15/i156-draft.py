# #156 draft for textures.py (apply after #158 lands).

# --- constants, after MARKING_COLOUR ---
# Water (#156, D156.3): M_Water pans a ripple normal map along each vertex's flow (COLOR_0), sampled at world XY / its
# TileM, so it reads no UVs; the glb carries the map (T_water_N, the normalTexture Interchange hands M_Water's
# NormalTexture) and UVs in the same world phase (water.py) for every other renderer. WATER_TILE_M is the map's repeat
# (the manifest's files.water.flow.normal_tile_m: the importer's TileM). Ripples of wavelengths WATER_RIPPLE_M with a
# k^-2 spectrum, their slopes WATER_SLOPE_RMS (rms tangent). Water stays flat-coloured (meshes.COLOURS): NORMAL_ONLY.
WATER_TILE_M = 4.0
WATER_PX = 512
WATER_RIPPLE_M = (0.08, 1.0)
WATER_SLOPE_RMS = 0.1
NORMAL_ONLY = frozenset({"water"})

# SPECS: "water": Spec(WATER_TILE_M, 0.03),  (roughness: meshes.ROUGHNESS's)


def _ripples() -> np.ndarray:
    """Water's normal map (NORMAL_ONLY), encoded 0..1, OpenGL (+y up the image), periodic over its tile: a height
    field summed from waves whose wavelengths divide WATER_TILE_M (so it wraps exactly), random phases."""
    px = WATER_PX
    rng = np.random.default_rng(1561)
    k = np.fft.fftfreq(px, d=WATER_TILE_M / px)  # cycles per metre
    kx, ky = np.meshgrid(k, k)
    kk = np.hypot(kx, ky)
    band = (kk >= 1 / WATER_RIPPLE_M[1]) & (kk <= 1 / WATER_RIPPLE_M[0])
    h = np.real(np.fft.ifft2(np.where(band, 1 / np.maximum(kk, 1e-9) ** 2, 0.0) * np.exp(2j * np.pi * rng.random((px, px)))))
    d = WATER_TILE_M / px
    gx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) / (2 * d)
    g_row = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) / (2 * d)  # rows run down the image
    s = WATER_SLOPE_RMS / np.sqrt((gx ** 2 + g_row ** 2).mean())
    v = np.stack([-gx * s, g_row * s, np.ones_like(gx)], axis=-1)
    return (v / np.linalg.norm(v, axis=-1, keepdims=True) + 1) / 2

# _made: if name in NORMAL_ONLY: return None, Image.fromarray(np.round(_ripples() * 255).astype(np.uint8), "RGB"), None
# meshes._material: if name in textures.NORMAL_ONLY: PBRMaterial(name=f"M_{name}", baseColorFactor=COLOURS[name],
#     normalTexture=textures.maps(name)[1], metallicFactor=0.0, roughnessFactor=ROUGHNESS.get(name, 0.9))
# water.py: uv_m world phase: u = E - E0, v = N0 - N (world.json origin), i.e. east and south from the origin.
# build.py: flow: {..., "normal_tile_m": textures.WATER_TILE_M}
