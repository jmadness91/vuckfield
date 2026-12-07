<#
.SYNOPSIS
  Build and verify Vuckfield region levels in Unreal without clicking anything, and screenshot every
  viewpoint. Prints each verdict and where the screenshots are.
.EXAMPLE
  unreal\Scripts\build_headless.ps1                        # every built region, with screenshots
  unreal\Scripts\build_headless.ps1 -Regions town-centre   # one region
  unreal\Scripts\build_headless.ps1 -NoScreenshots         # build + verify only (about a minute)
.NOTES
  Regions missing from build/regions are built by the pipeline first (-Rebuild rebuilds all of them).
  An editor window appears and closes itself when done (hard limit: -TimeoutMinutes, 100; the run gives up itself at 90).
  Outputs in unreal\Saved\Vuckfield\: report_<region>.json, screenshots\<region>\<viewpoint>.png,
  automation.json. Editor log: unreal\Saved\Logs\Vuckfield.log.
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
  [switch]$Rebuild
)
$ErrorActionPreference = "Stop"
$project = (Resolve-Path (Join-Path $PSScriptRoot "..\Vuckfield.uproject")).Path
$script = (Join-Path $PSScriptRoot "build_headless.py")
if (-not $Engine) {
  $Engine = Get-ChildItem "C:\Program Files\Epic Games" -Directory -Filter "UE_5.*" -ErrorAction SilentlyContinue |
    Sort-Object { [version]($_.Name -replace '^UE_', '') } | Select-Object -Last 1 -ExpandProperty FullName
}
$exe = Join-Path $Engine "Engine\Binaries\Win64\UnrealEditor.exe"
if (-not (Test-Path $exe)) { throw "UnrealEditor.exe not found; pass -Engine 'C:\path\to\UE_5.x'" }

# Regions are built locally (D17): build any that are missing (or all, with -Rebuild) before Unreal.
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$py = Join-Path $repo "pipeline\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
$wanted = if ($Regions.Count) { $Regions } else { Get-ChildItem (Join-Path $repo "regions") -Filter *.json | ForEach-Object { $_.BaseName } }
foreach ($id in $wanted) {
  if ($Rebuild -or -not (Test-Path (Join-Path $repo "build/regions/$id/manifest.json"))) {
    Write-Host "Building region $id (pipeline) ..."
    Push-Location (Join-Path $repo "pipeline")
    & $py -m vuckfield build $id | Out-Null
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) { throw "pipeline build of $id failed" }
  }
}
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

$saved = Join-Path $PSScriptRoot "..\Saved"
$summary = Join-Path $saved "Vuckfield\automation.json"
if (Test-Path $summary) { Remove-Item $summary }
# Keep rendering at full rate when the editor window is not in front.
$noThrottle = "-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False"
$uargs = @("`"$project`"", "`"-ExecCmds=py $script`"", "-unattended", "-nosplash", "-NoSound", "`"$noThrottle`"")
if ($Regions.Count) { $uargs += "-VuckfieldRegion=$($Regions -join ',')" }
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
if (-not (Test-Path $summary)) { Write-Host "No summary written; see $saved\Logs\Vuckfield.log"; exit 1 }
$s = Get-Content $summary -Raw | ConvertFrom-Json
$parts = @($s.regions.PSObject.Properties)
if ($s.world) { $parts += [pscustomobject]@{ Name = "world"; Value = $s.world } }
foreach ($r in $parts) {
  Write-Host ("{0}: {1}" -f $r.Name, $r.Value.verdict)
  if ($r.Value.spawn) { Write-Host ("  spawn: {0}" -f ($r.Value.spawn | ConvertTo-Json -Compress)) }
  foreach ($w in $r.Value.walks) { Write-Host ("  walk {0}: {1} ({2} of {3} m{4})" -f $w.id, $(if ($w.ok) { "PASS" } else { "FAIL" }), $w.reached_m, $w.length_m, $(if ($w.reason) { ", " + $w.reason } else { "" })) }
  foreach ($shot in $r.Value.screenshots) { Write-Host ("  {0,-22} {1}" -f $shot.id, ($(if ($shot.ok) { $shot.file } else { "MISSING" }))) }
}
# The world's PASS does not need the surround (#17): say whether it is there, so a check never claims it silently.
$rw = Join-Path $saved "Vuckfield\report_world.json"
if ($s.world -and (Test-Path $rw)) {
  $sur = (Get-Content $rw -Raw | ConvertFrom-Json).surround
  Write-Host ("surround: {0}" -f $(if ($sur) { "$($sur.triangles) triangles, rings $($sur.rings -join ' / ') m" } else { "NONE (python -m vuckfield surround)" }))
}
if ($s.error) { Write-Host "ERROR: $($s.error)" }
Write-Host "AUTOMATION: $($s.verdict)"
if ($s.verdict -ne "PASS") { exit 1 }
