# #171 mutation spec: python world-builder/mutate.py <this file>   (rv171's survivors R8, R9, R11 added)
TESTS = ["tests/test_ground.py"]
MUTANTS = [
    ("M1 landuse=recreation_ground not the town", "vuckfield/ground.py",
     '"brownfield",\n                         "recreation_ground"},', '"brownfield"},'),
    ("M2 leisure=recreation_ground not the town", "vuckfield/ground.py",
     '"leisure": {"park", "recreation_ground", "pitch",', '"leisure": {"park", "pitch",'),
    ("R8 wanted keeps only the priority covers", "vuckfield/ground.py",
     'return cover_of(tags) is not None or "building" in tags',
     'return cover_of(tags) in PRIORITY or "building" in tags'),
    ("R9 wanted drops landuse=recreation_ground", "vuckfield/ground.py",
     'return cover_of(tags) is not None or "building" in tags',
     'return (cover_of(tags) is not None and tags.get("landuse") != "recreation_ground") or "building" in tags'),
    ("R11 TOWN_SHARE 0.95", "vuckfield/ground.py", "TOWN_SHARE = 0.5 ", "TOWN_SHARE = 0.95 "),
    ("R12 TOWN_SHARE 0.05", "vuckfield/ground.py", "TOWN_SHARE = 0.5 ", "TOWN_SHARE = 0.05 "),
]
