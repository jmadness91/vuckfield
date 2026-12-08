<#
.SYNOPSIS
  Build and verify Vuckfield region levels in Unreal without clicking anything, and screenshot every
  viewpoint. Prints each verdict and where the screenshots are.
.EXAMPLE
  unreal\Scripts\build_headless.ps1 -Changed                # re-check only what changed since the last pass (D47)
  unreal\Scripts\build_headless.ps1 -Rebuild                # the full check: rebuild everything, check everything
  unreal\Scripts\build_headless.ps1                         # every built region, with screenshots
  unreal\Scripts\build_headless.ps1 -Regions town-centre    # one region
  unreal\Scripts\build_headless.ps1 -NoScreenshots          # build + verify only (about a minute)
.NOTES
  Regions missing from build/regions are built by the pipeline first (-Rebuild rebuilds all of them; -Changed
  rebuilds all of them unless the pipeline's inputs - its committed code, regions\ and world.json, the download
  cache, the venv's packages - are those build/ was made from), -Jobs at a time.
  -Changed (D47, unreal\Scripts\check_plan.py): a region whose outputs equal those of the last passing run is
  carried over; a changed one is re-checked in its own level; the world level is rebuilt, and in it only the
  viewpoints and walks near a changed region are shot and walked again, the rest carried over (D57); nothing
  changed, no editor. Any change to the Unreal side, or the engine, or a last full check over 24 h old, makes it a
  full check.
  A complete passing run (screenshots and walks) is recorded in unreal\Saved\Vuckfield\verified.json.
  An editor window appears and closes itself when done (hard limit: -TimeoutMinutes, 100; the run gives up itself at 90).
  Outputs in unreal\Saved\Vuckfield\: report_<region>.json, screenshots\<region>\<viewpoint>.png,
  automation.json, plan.json. Editor log: unreal\Saved\Logs\Vuckfield.log.
  PASS means placement, scale, orientation, heights, materials and ground under street viewpoints are
  right. Whether it LOOKS right is for a human (or Claude) looking at the screenshots.
#>
param(
  [string[]]$Regions = @(),
  [switch]$NoScreenshots,
  [switch]$NoWalks,
  [ValidateSet("sprint", "walk")][string]$WalkPace = "sprint",
  [string]$Engine = "",
  [int]$TimeoutMinutes = 100,
  [switch]$Rebuild,
  [switch]$Changed,
  [int]$Jobs = 3
)
$ErrorActionPreference = "Stop"
if ($Changed -and ($Rebuild -or $Regions.Count)) { throw "-Changed works out the regions itself; not with -Rebuild or -Regions" }
if (Get-Process UnrealEditor -ErrorAction SilentlyContinue) { throw "an Unreal editor is already running; one run at a time" }
$t0 = Get-Date
$project = (Resolve-Path (Join-Path $PSScriptRoot "..\Vuckfield.uproject")).Path
$script = (Join-Path $PSScriptRoot "build_headless.py")
$planner = (Join-Path $PSScriptRoot "check_plan.py")
if (-not $Engine) {
  $Engine = Get-ChildItem "C:\Program Files\Epic Games" -Directory -Filter "UE_5.*" -ErrorAction SilentlyContinue |
    Sort-Object { [version]($_.Name -replace '^UE_', '') } | Select-Object -Last 1 -ExpandProperty FullName
}
$exe = Join-Path $Engine "Engine\Binaries\Win64\UnrealEditor.exe"
if (-not (Test-Path $exe)) { throw "UnrealEditor.exe not found; pass -Engine 'C:\path\to\UE_5.x'" }

# Regions are built locally (D17), several at once; check_plan.py says which and why.
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$py = Join-Path $repo "pipeline\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
$pargs = @("pipeline", "--jobs", $Jobs) + $Regions
if ($Rebuild) { $pargs += "--force" } elseif (-not $Changed) { $pargs += "--missing" }
& $py $planner @pargs
if ($LASTEXITCODE -ne 0) { throw "pipeline build failed (logs: unreal\Saved\Vuckfield\pipeline\<region>.log)" }
# Rejoin the world every run (under a second), so a changed world.json or region is never seen stale.
if (Test-Path (Join-Path $repo "world.json")) {
  Push-Location (Join-Path $repo "pipeline"); & $py -m vuckfield world | Out-Null; $code = $LASTEXITCODE; Pop-Location
  if ($code -ne 0) { throw "pipeline world build failed (python -m vuckfield world says why)" }
  # The coarse ground round the world (#17); seconds once its DTM is cached. Without it (e.g. the EA is down) the
  # world still builds, with the void past its edge; a stale one could cover a newly added region, so it goes.
  Push-Location (Join-Path $repo "pipeline"); & $py -m vuckfield surround | Out-Null; $code = $LASTEXITCODE; Pop-Location
  if ($code -ne 0) {
    Remove-Item (Join-Path $repo "build/world/surround.*") -ErrorAction SilentlyContinue
    Write-Host "WARNING: no surround (python -m vuckfield surround says why); the world is built without it"
  }
}
$tPipeline = Get-Date

# What Unreal must re-check (D47): everything, unless -Changed.
$qargs = @("plan", "--engine", $Engine, "--pace", $WalkPace) + $Regions
if (-not $Changed) { $qargs += "--full" }
& $py $planner @qargs
if ($LASTEXITCODE -ne 0) { throw "check_plan.py plan failed" }
$saved = Join-Path $PSScriptRoot "..\Saved"
$plan = Get-Content (Join-Path $saved "Vuckfield\plan.json") -Raw | ConvertFrom-Json
$summary = Join-Path $saved "Vuckfield\automation.json"
if (Test-Path $summary) { Remove-Item $summary }
if ($plan.mode -eq "nothing") {
  Write-Host ("pipeline {0:N1} min; no editor run" -f ($tPipeline - $t0).TotalMinutes)
  Write-Host "AUTOMATION: NOTHING CHANGED (every region and the world as last verified; see plan above)"
  exit 0
}
# The record forgets what this run rebuilds: if it then fails, those levels are not vouched for (D47).
& $py $planner begin
if ($LASTEXITCODE -ne 0) { throw "check_plan.py begin failed" }
# Keep rendering at full rate when the editor window is not in front.
$noThrottle = "-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False"
$uargs = @("`"$project`"", "`"-ExecCmds=py $script`"", "-unattended", "-nosplash", "-NoSound", "`"$noThrottle`"",
           "-VuckfieldPlan")
if ($NoScreenshots) { $uargs += "-VuckfieldNoShots" }
if ($NoWalks) { $uargs += "-VuckfieldNoWalks" }
$uargs += "-VuckfieldWalkPace=$WalkPace"

Write-Host "Running $exe ..."
$p = Start-Process -FilePath $exe -ArgumentList ($uargs -join " ") -PassThru
if (-not $p.WaitForExit($TimeoutMinutes * 60 * 1000)) {
  Stop-Process -Id $p.Id -Force
  Write-Host "TIMEOUT after $TimeoutMinutes minutes; editor killed. See $saved\Logs\Vuckfield.log"
  exit 2
}
$tUnreal = Get-Date
if (-not (Test-Path $summary)) { Write-Host "No summary written; see $saved\Logs\Vuckfield.log"; exit 1 }
$s = Get-Content $summary -Raw | ConvertFrom-Json
$parts = @($s.regions.PSObject.Properties)
if ($s.world) { $parts += [pscustomobject]@{ Name = "world"; Value = $s.world } }
foreach ($r in $parts) {
  Write-Host ("{0}: {1}" -f $r.Name, $r.Value.verdict)
  if ($r.Value.spawn) { Write-Host ("  spawn: {0}" -f ($r.Value.spawn | ConvertTo-Json -Compress)) }
  foreach ($w in $r.Value.walks) { Write-Host ("  walk {0}: {1} ({2} of {3} m{4})" -f $w.id, $(if ($w.ok) { "PASS" } else { "FAIL" }), $w.reached_m, $w.length_m, $(if ($w.reason) { ", " + $w.reason } else { "" })) }
  if ($r.Value.walked_in_world) { Write-Host ("  walked in the world: {0}" -f ($r.Value.walked_in_world -join ", ")) }
  foreach ($shot in $r.Value.screenshots) { Write-Host ("  {0,-22} {1}" -f $shot.id, ($(if ($shot.ok) { $shot.file } else { "MISSING" }))) }
}
foreach ($c in @($plan.carry.PSObject.Properties)) {
  Write-Host ("{0}: CARRIED OVER (outputs as verified on {1})" -f $c.Name, $c.Value.commit)
}
# The world's PASS does not need the surround (#17): say whether it is there, so a check never claims it silently.
$rw = Join-Path $saved "Vuckfield\report_world.json"
if ($s.world -and (Test-Path $rw)) {
  $sur = (Get-Content $rw -Raw | ConvertFrom-Json).surround
  Write-Host ("surround: {0}" -f $(if ($sur) { "$($sur.triangles) triangles, rings $($sur.rings -join ' / ') m" } else { "NONE (python -m vuckfield surround)" }))
}
if ($s.imports) { Write-Host ("imports: {0} imported, {1} reused" -f $s.imports.imported, $s.imports.reused) }
Write-Host ("time: pipeline {0:N1} min, Unreal {1:N1} min" -f ($tPipeline - $t0).TotalMinutes, ($tUnreal - $tPipeline).TotalMinutes)
if ($s.error) { Write-Host "ERROR: $($s.error)" }
if ($s.verdict -ne "PASS") { Write-Host "AUTOMATION: $($s.verdict) ($($plan.mode))"; exit 1 }
if ($NoScreenshots -or $NoWalks) {
  Write-Host "AUTOMATION: PASS ($($plan.mode)), NOT RECORDED as verified: screenshots or walks were skipped"; exit 0
}
& $py $planner record
if ($LASTEXITCODE -ne 0) { Write-Host "AUTOMATION: PASS ($($plan.mode)), NOT RECORDED (above): do not claim it"; exit 3 }
# The world's walks and viewpoints carried over (D57), named once the record holds them, so a check never claims
# them silently (a failed or unrecorded run carries nothing: `begin` voided the world's record).
if ($s.world -and $plan.world_carry) {
  foreach ($w in @($plan.world_carry.walks)) {
    if ($w) { Write-Host ("world walk {0}: CARRIED OVER ({1} of {2} m, as verified on {3})" -f $w.id, $w.reached_m, $w.length_m, $w.commit) }
  }
  if ($plan.world_carry.shots) {
    $kept = @($plan.world_carry.shots.PSObject.Properties | ForEach-Object { $_.Name })
    if ($kept.Count) { Write-Host ("world viewpoints CARRIED OVER ({0}): {1}" -f $kept.Count, ($kept -join ", ")) }
  }
}
Write-Host "AUTOMATION: PASS ($($plan.mode))"
