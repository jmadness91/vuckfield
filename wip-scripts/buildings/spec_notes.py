"""The re-review's surviving mutants (rv1576b A06, A09, A18, A19) against tests/test_cars.py after the notes' fixes."""
TESTS = ["tests/test_cars.py"]
C = "vuckfield/cars.py"
MUTANTS = [
    ("A06 grid 0.14 m", C, "FLOOR_STEP_M = 0.1 ", "FLOOR_STEP_M = 0.14 "),
    ("A09 grid 5 cm in from the ends", C,
     "np.linspace(-length / 2, length / 2, math.ceil(length / FLOOR_STEP_M - 1e-9) + 1)",
     "np.linspace(-length / 2 + 0.05, length / 2 - 0.05, math.ceil(length / FLOOR_STEP_M - 1e-9) + 1)"),
    ("A18 refusal 5 mm late", C, "_body(h.way.id, k)) < 0.0:  # to the kerb", "_body(h.way.id, k)) < -0.005:  # to the kerb"),
    ("A19 refusal 5 mm early", C, "_body(h.way.id, k)) < 0.0:  # to the kerb", "_body(h.way.id, k)) < 0.005:  # to the kerb"),
]
