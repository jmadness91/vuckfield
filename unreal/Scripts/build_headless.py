"""Build region levels without touching the editor UI; the editor quits when this script returns.

Run by build_headless.ps1 (or directly):
    UnrealEditor-Cmd.exe Vuckfield.uproject -ExecutePythonScript=<this file> "-VuckfieldRegion=<id>[,<id>...]"
-ExecutePythonScript waits for the asset registry's initial scan, then runs this and exits, so the
build must be synchronous (a deferred tick callback never runs). Each region writes
Saved/Vuckfield/report_<id>.json and logs "VUCKFIELD BUILD <id>: PASS|FAIL".
"""
import unreal

import vuckfield_ue

regions = vuckfield_ue.available_regions()
for tok in unreal.SystemLibrary.get_command_line().split():
    if tok.lower().startswith("-vuckfieldregion="):
        regions = tok.split("=", 1)[1].strip('"').split(",")

for region in regions:
    verdict = "FAIL"
    try:
        verdict = vuckfield_ue.build_level(region)
    except Exception as exc:  # noqa: BLE001 - report and carry on with the next region
        unreal.log_error(f"VUCKFIELD HEADLESS: {region}: {type(exc).__name__}: {exc}")
    unreal.log(f"VUCKFIELD HEADLESS DONE {region}: {verdict}")
