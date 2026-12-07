<#
.SYNOPSIS
  Shoot the same views under several variants in ONE already-built level (minutes, not a 25-minute run per guess).
.EXAMPLE
  unreal\Scripts\experiment.ps1 -Name smudge -Level new-town -Viewpoints roundabout `
    -Variants base, "hide:crown_", "noshadow:crown_", "cvar:r.Lumen.ScreenProbeGather.ScreenTraces=0", base
  unreal\Scripts\experiment.ps1 -Name close -Level world -Camera "eaves=12000,-3400,5200,-5,130" -Variants base,"hide:crown_"
.NOTES
  Variant syntax (ops joined by '+'): base | hide:<mesh path text> | noshadow:<text> | nodf:<text> | df:<text> | cvar:<name>=<value>
  | prop:<actor label>.<property>=<value> (Sun, SkyLight, SkyAtmosphere, HeightFog; .z=<cm> moves the actor);
  see unreal/Content/Python/vuckfield_ue/experiment.py. A variant whose op fails is not shot (its error is printed). Shoot `base` first and last: the two differ only by noise,
  and a variant no further from base than that may simply have done nothing (r.Lumen.DiffuseIndirect.Allow=0 took,
  yet changed nothing measurable on 2026-12-07): say so rather than count it as evidence.
  Uses the levels the last build_headless.ps1 run built and saves nothing; never run it while that runs.
  Outputs unreal\Saved\Vuckfield\experiments\<Name>\<view>--<i>-<variant>.png and summary.json.
  Measure and pair the shots with unreal\Scripts\compare_shots.py.
#>
param(
  [Parameter(Mandatory)][string]$Name,
  [Parameter(Mandatory)][string]$Level,          # a region id, or "world"
  [string[]]$Viewpoints = @(),                   # viewpoint ids from that level's manifest
  [string[]]$Camera = @(),                       # "id=x,y,z,pitch,yaw" (cm, degrees) for a closer look
  [Parameter(Mandatory)][string[]]$Variants,
  [double]$SettleSeconds = 8,
  [string]$Engine = "",
  [int]$TimeoutMinutes = 20
)
$ErrorActionPreference = "Stop"
if (Get-Process UnrealEditor -ErrorAction SilentlyContinue) { throw "an Unreal editor is already running; one run at a time" }
$project = (Resolve-Path (Join-Path $PSScriptRoot "..\Vuckfield.uproject")).Path
$script = Join-Path $PSScriptRoot "experiment.py"
if (-not $Engine) {
  $Engine = Get-ChildItem "C:\Program Files\Epic Games" -Directory -Filter "UE_5.*" -ErrorAction SilentlyContinue |
    Sort-Object { [version]($_.Name -replace '^UE_', '') } | Select-Object -Last 1 -ExpandProperty FullName
}
$exe = Join-Path $Engine "Engine\Binaries\Win64\UnrealEditor.exe"
if (-not (Test-Path $exe)) { throw "UnrealEditor.exe not found; pass -Engine 'C:\path\to\UE_5.x'" }

$out = Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..")).Path "Saved\Vuckfield\experiments\$Name"
if (Test-Path $out) { Remove-Item -Recurse -Force $out }
New-Item -ItemType Directory -Force $out | Out-Null
$cams = foreach ($c in $Camera) {
  $id, $nums = $c -split "=", 2
  $v = [double[]]($nums -split ",")
  if ($v.Count -ne 5) { throw "-Camera '$c': want id=x,y,z,pitch,yaw" }
  [ordered]@{ id = $id; location_cm = @($v[0], $v[1], $v[2]); pitch = $v[3]; yaw = $v[4] }
}
$spec = [ordered]@{ name = $Name; level = $Level; viewpoints = @($Viewpoints); cameras = @($cams);
                    variants = @($Variants); settle_s = $SettleSeconds; out_dir = $out }
$specPath = Join-Path $out "spec.json"
$spec | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 $specPath

$noThrottle = "-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False"
$uargs = @("`"$project`"", "`"-ExecCmds=py $script`"", "-unattended", "-nosplash", "-NoSound", "`"$noThrottle`"",
           "`"-VuckfieldExperiment=$specPath`"")
Write-Host "Running $exe ($($Variants.Count) variants) ..."
$p = Start-Process -FilePath $exe -ArgumentList ($uargs -join " ") -PassThru
$summary = Join-Path $out "summary.json"
$deadline = (Get-Date).AddMinutes($TimeoutMinutes)
while (-not $p.HasExited -and -not (Test-Path $summary) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 5 }
# The editor quits itself after the summary; give it a minute, then make sure it is gone (one run at a time).
if (-not $p.WaitForExit(60 * 1000)) { Stop-Process -Id $p.Id -Force; Write-Host "(editor did not exit; stopped)" }
if (-not (Test-Path $summary)) { Write-Host "No summary written; see unreal\Saved\Logs\Vuckfield.log"; exit 1 }
$s = Get-Content $summary -Raw | ConvertFrom-Json
foreach ($shot in $s.shots) { Write-Host ("  {0} [{1}] {2,-50} {3}" -f $shot.view, $shot.index, $shot.variant, $(if ($shot.ok) { $shot.file } elseif ($shot.error) { "NOT SHOT: $($shot.error)" } else { "MISSING" })) }
if ($s.error) { Write-Host "ERROR: $($s.error)" }
Write-Host "EXPERIMENT: $($s.verdict)"
if ($s.verdict -ne "PASS") { exit 1 }
