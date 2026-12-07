"""Entry point for experiment.ps1: -VuckfieldExperiment=<spec.json>. See vuckfield_ue/experiment.py."""
import unreal

from vuckfield_ue import experiment

spec = None
for tok in unreal.SystemLibrary.get_command_line().split():
    if tok.strip('"').lower().startswith("-vuckfieldexperiment="):
        spec = tok.strip('"').split("=", 1)[1]
if not spec:
    unreal.log_error("VUCKFIELD EXPERIMENT: no -VuckfieldExperiment=<spec.json> on the command line")
    unreal.SystemLibrary.quit_editor()
else:
    experiment.run(spec)
