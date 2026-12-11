# #106 round 2 note 1: shared_gable's complex-roof branch (the reviewer's A1/A2 survived 5dd4a08's tests).
TESTS = ["tests/test_roof_covers.py"]
R = "vuckfield/roofs.py"
OTHER = "            ws = [w for i, w in enumerate(roof.wings) if i not in g.wings]"
SPLICE = "            ws[min(g.wings):min(g.wings)] = pair"
MUTANTS = [
    ("A1 other-wings-flagged", R, OTHER,
     "            ws = [replace(w, shared=True) for i, w in enumerate(roof.wings) if i not in g.wings]"),
    ("A2 spliced-pair-unflagged", R, SPLICE,
     "            ws[min(g.wings):min(g.wings)] = [replace(w, shared=False) for w in pair]"),
]
