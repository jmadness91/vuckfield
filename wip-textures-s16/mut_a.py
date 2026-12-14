"""#156 step 3 mutants, part A: the map (textures.py)."""
TESTS = ["tests/test_water.py", "tests/test_textures.py"]
T = "vuckfield/textures.py"
MUTANTS = [
    ("A1 tile 2 m", T, "WATER_TILE_M = 4.0", "WATER_TILE_M = 2.0"),
    ("A2 256 px", T, "WATER_PX = 512", "WATER_PX = 256"),
    ("A3 ripples from 8 cm", T, "WATER_RIPPLE_M = (0.1, WATER_TILE_M / 3)", "WATER_RIPPLE_M = (0.08, WATER_TILE_M / 3)"),
    ("A4 ripples to 2 m", T, "WATER_RIPPLE_M = (0.1, WATER_TILE_M / 3)", "WATER_RIPPLE_M = (0.1, WATER_TILE_M / 2)"),
    ("A5 power 2", T, "WATER_RIPPLE_POWER = 2.5", "WATER_RIPPLE_POWER = 2.0"),
    ("A6 slopes 0.12", T, "WATER_SLOPE_RMS = 0.1", "WATER_SLOPE_RMS = 0.12"),
    ("A7 green down", T, "n = np.stack([-ge * scale, gs * scale,", "n = np.stack([-ge * scale, -gs * scale,"),
    ("A8 red west", T, "n = np.stack([-ge * scale, gs * scale,", "n = np.stack([ge * scale, gs * scale,"),
    ("A9 axes swapped", T, "kx, ks = np.meshgrid(k, k)", "ks, kx = np.meshgrid(k, k)"),
    ("A10 unseeded", T, "np.random.default_rng(1564)", "np.random.default_rng()"),
    ("A11 not unit", T, "    return n / np.linalg.norm(n, axis=-1, keepdims=True)\n\n\ndef _wave_noise",
     "    return n\n\n\ndef _wave_noise"),
    ("A12 no water material", T, 'NORMAL_ONLY = frozenset({"water"})', "NORMAL_ONLY = frozenset()"),
    ("A13 rough 0.05", T, '"water": Spec(WATER_TILE_M, 0.03)', '"water": Spec(WATER_TILE_M, 0.05)'),
    ("A14 spec tile 1 m", T, '"water": Spec(WATER_TILE_M, 0.03)', '"water": Spec(1.0, 0.03)'),
    ("A15 band edge exact", T, "band = (kk >= 1 / WATER_RIPPLE_M[1] - 1e-9)", "band = (kk >= 1 / WATER_RIPPLE_M[1])"),
    ("A16 gs along columns", T, "gs = np.fft.ifft2(2j * np.pi * ks * spec).real",
     "gs = np.fft.ifft2(2j * np.pi * kx * spec).real"),
    ("A17 base colour too", T, "        return None, Image.fromarray(np.round((_ripples() + 1) / 2 * 255)",
     "        return Image.new('RGB', (4, 4)), Image.fromarray(np.round((_ripples() + 1) / 2 * 255)"),
]
