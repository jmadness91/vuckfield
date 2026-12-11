# Mutation spec for #106 (D106.1, the hybrid: courses from a shared gable's ridge, else from the eaves): every changed
# line of roofs.py (Wing.shared, shared_gable's two flags, building_part_groups' local wings, _course_origin, _roof_uv).
TESTS = ["tests/test_roof_covers.py"]

ORIG = "    return ground + (w.ridge if w.shared else w.eave)"
CALL = "_roof_uv(v3, f, _course_origin(wings[k], roof.ground), wings[k].frame,"
RET = "return np.column_stack([v3[:, :2] @ eave, (v3[:, 2] - origin_z) / horizontal])  # its rise over sin(pitch)"
R = "vuckfield/roofs.py"

MUTANTS = [
    ("M1 always-eave (main)", R, ORIG, "    return ground + w.eave"),
    ("M2 always-ridge", R, ORIG, "    return ground + w.ridge"),
    ("M3 shared-the-other-way", R, ORIG, "    return ground + (w.eave if w.shared else w.ridge)"),
    ("M4 roof-ridge", R, CALL, "_roof_uv(v3, f, roof.ground + (roof.ridge if wings[k].shared else wings[k].eave), "
                               "wings[k].frame,"),
    ("M5 first-wing", R, CALL, "_roof_uv(v3, f, _course_origin(wings[0], roof.ground), wings[k].frame,"),
    ("M6 piece-own-top-if-shared", R, CALL,
     "_roof_uv(v3, f, float(v3[:, 2].max()) if wings[k].shared else roof.ground + wings[k].eave, wings[k].frame,"),
    ("M7 highest-ridge-if-shared", R, CALL,
     "_roof_uv(v3, f, roof.ground + max(w.ridge for w in wings) if wings[k].shared else roof.ground + "
     "wings[k].eave, wings[k].frame,"),
    ("M8 ground-dropped", R, ORIG, "    return (w.ridge if w.shared else w.eave)"),
    ("M9 sine-times", R, RET, "return np.column_stack([v3[:, :2] @ eave, (v3[:, 2] - origin_z) * horizontal])"),
    ("M10 sign", R, RET, "return np.column_stack([v3[:, :2] @ eave, (origin_z - v3[:, 2]) / horizontal])"),
    ("M11 widened-gable-unflagged", R, "wing = Wing(frame, shape, eave, r.top - eave, shared=True)",
     "wing = Wing(frame, shape, eave, r.top - eave)"),
    ("M12 lean-tos-unflagged", R,
     "pair = tuple(replace(w, shared=True) for w in ridge_wings(g.frame, g.along, r))",
     "pair = ridge_wings(g.frame, g.along, r)"),
    ("M13 local-wings-drop-flag", R, "wings = [replace(w, frame=w.frame.shifted(-ox, -oy)) for w in roof.wings]",
     "wings = [Wing(w.frame.shifted(-ox, -oy), w.shape, w.eave, w.rise) for w in roof.wings]"),
    ("M14 shared-default-true", R,
     "    shared: bool = False  # #96: on a gable its neighbours share (shared_gable): courses from its ridge (D106.1)",
     "    shared: bool = True"),
]
