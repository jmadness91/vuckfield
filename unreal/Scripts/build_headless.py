"""Unattended run: build + verify regions, screenshot every viewpoint, quit. See vuckfield_ue/automation.py.

Run by build_headless.ps1, through -ExecCmds="py <this file>" (not -ExecutePythonScript, which would
quit before anything renders). Options on the editor command line:
    -VuckfieldRegion=<id>[,<id>...]   default: every built region
    -VuckfieldNoShots                 build and verify only
"""
import unreal

from vuckfield_ue import automation

regions, shots = None, True
for tok in unreal.SystemLibrary.get_command_line().split():
    low = tok.lower().strip('"')
    if low.startswith("-vuckfieldregion="):
        regions = tok.strip('"').split("=", 1)[1].split(",")
    elif low == "-vuckfieldnoshots":
        shots = False

automation.run(regions, screenshots=shots)
