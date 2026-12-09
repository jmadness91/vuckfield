"""Unattended run: build + verify regions, screenshot every viewpoint, quit. See vuckfield_ue/automation.py.

Run by build_headless.ps1, through -ExecCmds="py <this file>" (not -ExecutePythonScript, which would
quit before anything renders). Options on the editor command line:
    -VuckfieldPlan                    follow check_plan.py's plan, Saved/Vuckfield/plan.json (D47): the regions to
                                      re-check, the imports to reuse, the walks the world level walks
    -VuckfieldStream                  started before the pipeline (#103): Saved/Vuckfield/prestart.json says which
                                      camera befores to shoot and which imports to reuse; go.json, then plan.json
    -VuckfieldParent=<pid>            the script that started this run: if it dies before go.json, the run is off
    -VuckfieldRegion=<id>[,<id>...]   default: every built region (ignored with a plan)
    -VuckfieldNoShots                 no screenshots
    -VuckfieldNoWalks                 no Play-in-Editor walks
    -VuckfieldWalkPace=walk           walk the routes at walking pace (default: sprint, quicker)
"""
import json
import os

import unreal

from vuckfield_ue import _full, automation

regions, shots, walks, pace, plan, stream, parent = None, True, True, "sprint", None, None, None
for tok in unreal.SystemLibrary.get_command_line().split():
    low = tok.lower().strip('"')
    if low == "-vuckfieldstream":
        try:
            with open(os.path.join(_full(unreal.Paths.project_saved_dir()), "Vuckfield", "prestart.json"),
                      encoding="utf-8") as f:
                stream = json.load(f)
        except (OSError, ValueError) as e:
            unreal.log_error(f"VUCKFIELD AUTOMATION: no usable prestart.json ({e}); quitting")
            unreal.SystemLibrary.quit_editor()
            raise
    elif low.startswith("-vuckfieldregion="):
        regions = tok.strip('"').split("=", 1)[1].split(",")
    elif low == "-vuckfieldplan":
        try:
            with open(os.path.join(_full(unreal.Paths.project_saved_dir()), "Vuckfield", "plan.json"),
                      encoding="utf-8") as f:
                plan = json.load(f)
        except (OSError, ValueError) as e:  # no summary is written: build_headless.ps1 says so, instead of waiting
            unreal.log_error(f"VUCKFIELD AUTOMATION: no usable plan.json ({e}); quitting")
            unreal.SystemLibrary.quit_editor()
            raise
    elif low == "-vuckfieldnoshots":
        shots = False
    elif low == "-vuckfieldnowalks":
        walks = False
    elif low.startswith("-vuckfieldwalkpace="):
        pace = low.split("=", 1)[1]
    elif low.startswith("-vuckfieldparent="):
        parent = int(low.split("=", 1)[1])

automation.run(regions, screenshots=shots, walks=walks, pace=pace, plan=plan, stream=stream, parent=parent)
