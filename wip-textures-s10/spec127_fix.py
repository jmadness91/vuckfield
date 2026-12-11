# Textures s10, #127 step 2 review fixes: the reviewer's 19 survivors (its spec127.py, by name) and the new code
# (glb.wrap's clamps, rim_starts' gentlest turn), against test_textures and test_ground without the reviewer's four
# slow photo tests (their mutants are the survivors' kind; the named-values test is fast).
import runpy
from pathlib import Path

_R = Path(r"C:\Users\jnutk\AppData\Local\Temp\claude\e5e76f4691bb8aea\e2f3177e-4d84-411f-a96f-b7a40b7752b3\scratchpad"
          r"\rev-textures-s10-127\spec127.py")
_s = runpy.run_path(str(_R))
_SURV = {"S7", "P1", "P2", "P3", "P6", "P7", "P8", "T2", "T3", "T5", "T6", "T7", "T8", "T11", "T12", "T13", "T17", "T19",
         "T21"}
TESTS = ["tests/test_textures.py", "tests/test_ground.py", "-k",
         "not disk_cache and not roofs_are_photographic and not glb_stores and not photographic_materials_have "
         "and not tarmac_is_its_photograph"]
GL, TX = "vuckfield/glb.py", "vuckfield/textures.py"
MUTANTS = [m for m in _s["MUTANTS"] if m[0].split()[0] in _SURV] + [
    ("W1 no clamp in v", GL, 'MIRRORED_REPEAT if x in textures.MIRROR_V else CLAMP_TO_EDGE if one == "v" else REPEAT',
     "MIRRORED_REPEAT if x in textures.MIRROR_V else REPEAT"),
    ("W2 no clamp in u", GL, 'return (CLAMP_TO_EDGE if one == "u" else REPEAT,', "return (REPEAT,"),
    ("W3 one sampler for all", GL, '                tex["sampler"] = samplers.setdefault(wraps, len(samplers))',
     '                tex["sampler"] = samplers.setdefault(wraps, 0)'),
    ("W4 sampler on default too", GL, "            if wraps != (REPEAT, REPEAT):  # glTF's default: no sampler",
     "            if True:"),
    ("R1 start blind to the turn", TX, "    order = np.lexsort((idx, xy[idx, 1], xy[idx, 0], -turn))",
     "    order = np.lexsort((idx, xy[idx, 1], xy[idx, 0]))"),
    ("R2 start at the sharpest turn", TX, "    order = np.lexsort((idx, xy[idx, 1], xy[idx, 0], -turn))",
     "    order = np.lexsort((idx, xy[idx, 1], xy[idx, 0], turn))"),
]
