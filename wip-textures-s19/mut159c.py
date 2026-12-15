# #159 follow-up (D159.2) mutation spec: python world-builder/mutate.py <this file>   (rv159c's R1, R2, R13 added)
TESTS = ["tests/test_ground.py"]
CALL = "[street_plan.roads_near, street_plan.drawn_near, *drawn]"
MUTANTS = [
    ("M1 bare takes paved_near", "vuckfield/build.py", CALL, "[street_plan.roads_near, street_plan.paved_near, *drawn]"),
    ("M2 bare drops the carriageways", "vuckfield/build.py", CALL, "[street_plan.drawn_near, *drawn]"),
    ("M3 bare drops what else is drawn", "vuckfield/build.py", CALL, "[street_plan.roads_near, street_plan.drawn_near]"),
    ("M4 bare takes both paved sets", "vuckfield/build.py", CALL,
     "[street_plan.roads_near, street_plan.drawn_near, street_plan.paved_near, *drawn]"),
    ("R1 drawn_near -> paved (the box's)", "vuckfield/build.py", CALL, "[street_plan.roads_near, street_plan.paved, *drawn]"),
    ("R2 roads_near -> carriageway (the box's)", "vuckfield/build.py", CALL,
     "[street_plan.carriageway, street_plan.drawn_near, *drawn]"),
    ("R13 the last drawn thing dropped", "vuckfield/build.py", CALL,
     "[street_plan.roads_near, street_plan.drawn_near, *drawn[:-1]]"),
]
