"""Unattended run: build + verify regions, screenshot every viewpoint, quit. See vuckfield_ue/automation.py.

Run by build_headless.ps1, through -ExecCmds="py <this file>" (not -ExecutePythonScript, which would
quit before anything renders). Options on the editor command line:
    -VuckfieldRegion=<id>[,<id>...]   default: every built region
    -VuckfieldNoShots                 no screenshots
    -VuckfieldNoWalks                 no Play-in-Editor walks
    -VuckfieldWalkPace=walk           walk the routes at walking pace (default: sprint, quicker)
"""
import unreal

from vuckfield_ue import automation

regions, shots, walks, pace = None, True, True, "sprint"
for tok in unreal.SystemLibrary.get_command_line().split():
    low = tok.lower().strip('"')
    if low.startswith("-vuckfieldregion="):
        regions = tok.strip('"').split("=", 1)[1].split(",")
    elif low == "-vuckfieldnoshots":
        shots = False
    elif low == "-vuckfieldnowalks":
        walks = False
    elif low.startswith("-vuckfieldwalkpace="):
        pace = low.split("=", 1)[1]

automation.run(regions, screenshots=shots, walks=walks, pace=pace)
