<#
.SYNOPSIS
  Shoot the same views under several variants in ONE already-built level (minutes, not a 25-minute run per guess).
.EXAMPLE
  unreal\Scripts\experiment.ps1 -Name smudge -Level new-town -Viewpoints roundabout `
    -Variants base, "hide:crown_", "noshadow:crown_", "cvar:r.Lumen.ScreenProbeGather.ScreenTraces=0", base
  unreal\Scripts\experiment.ps1 -Name close -Level world -Camera "eaves=12000,-3400,5200,-5,130" -Variants base,"hide:crown_"
  unreal\Scripts\experiment.ps1 -Name after-x -Level world -CamerasFrom unreal\Saved\Vuckfield\experiments\before-x\spec.json -Variants base
  unreal\Scripts\experiment.ps1 -Name after-xy -Level world -CamerasFrom ...\before-x\spec.json, ...\before-y\spec.json -Variants base
.NOTES
  Variant syntax (ops joined by '+'): base | hide:<mesh path text> | noshadow:<text> | nodf:<text> | df:<text> | cvar:<name>=<value>
  | prop:<actor label>.<property>=<value> (Sun, SkyLight, SkyAtmosphere, HeightFog; .z=<cm> moves the actor);
  see unreal/Content/Python/vuckfield_ue/experiment.py. A variant whose op fails is not shot (its error is printed). Shoot `base` first and last: the two differ only by noise,
  and a variant no further from base than that may simply have done nothing (r.Lumen.DiffuseIndirect.Allow=0 took,
  yet changed nothing measurable on 2026-12-07): say so rather than count it as evidence.
  Uses the levels the last build_headless.ps1 run built and saves nothing (but -Reload, which saves the region level
  it tests); never run it while that runs.
  Outputs unreal\Saved\Vuckfield\experiments\<Name>\<view>--<i>-<variant>.png and summary.json.
  -CamerasFrom <spec.json>[, <spec.json> ...] shoots earlier experiments' viewpoints and cameras again, first, in their
  order (the "after" of a "before" shot on the old level); a camera named in two specs is refused. Committed camera
  files (world-builder\cameras, #103) are shot by the checks themselves; check one with unreal\Scripts\cameras.py,
  pick new cameras with unreal\Scripts\pick_cameras.py. Their cameras
  are fixed; their viewpoints are looked up again in the new manifest, and a street viewpoint follows the ground, so
  after a change to the ground it is not quite the same camera (use -Camera for that).
  Measure and pair the shots with unreal\Scripts\compare_shots.py.
  -Sweep (#121) shoots no variants: a settle sweep. At each view, the reference (-Reference, move:load seconds) first
  and last and each -Sweep pair between, every shot after a cut from the view a check shoots before it (-PreSeconds
  there first). Read it with unreal\Scripts\settle_report.py experiments\<Name>. Quote the pairs:
    unreal\Scripts\experiment.ps1 -Name settle -Level world -Viewpoints harlands--aerial, west-park--seam-east-rocks-road `
      -Sweep "2:4", "1:1.5", "0.5:1", "0.5:0.5", "0.25:0.25" -TimeoutMinutes 30
#>
param(
  [Parameter(Mandatory)][string]$Name,
  [Parameter(Mandatory)][string]$Level,          # a region id, or "world"
  [string[]]$Viewpoints = @(),                   # viewpoint ids from that level's manifest
  [string[]]$Camera = @(),                       # "id=x,y,z,pitch,yaw" (cm, degrees) for a closer look
  [string[]]$CamerasFrom = @(),                  # earlier experiments' spec.json files: their views again, then these
  [string[]]$Variants = @(),
  [double]$SettleSeconds = 8,
  [string[]]$Sweep = @(),                        # "move:load" seconds after a cut, e.g. "2:4" (a check's, before #121)
  [string[]]$Passes = @(),                       # "move:load": every view once in order a pass, as a check shoots
  [string]$Reference = "2:10",
  [double]$PreSeconds = 6,
  [switch]$Play,                                 # #168: Play the world level and test the testing tools (their shots);
                                                 # live: it presses F6/Tab/F7 in the editor's window, takes the mouse
                                                 # into Play and uses the clipboard (its text put back after)
  [string]$Reload = "",                          # #185: the water's collision as loaded, set as the importer sets it,
                                                 # then after the level's SAVE and load and in Play; a control mesh
                                                 # (path text, e.g. /buildings/) set the old way. Saves a region level
  [string]$Engine = "",
  [int]$TimeoutMinutes = 20
)
$ErrorActionPreference = "Stop"
if (@(@($Variants.Count, $Sweep.Count, $Passes.Count, [int][bool]$Play, [int][bool]$Reload) | Where-Object { $_ }).Count -ne 1) {
  throw "give one of -Variants, -Sweep (a settle sweep), -Passes (every view once a pass), -Play (#168's tools) or -Reload (#185)"
}
if ($Play -and $Level -ne "world") { throw "-Play tests the testing tools in the world level: -Level world" }
if ($Reload -and $Level -eq "world") { throw "-Reload saves the level it tests: a region level, not the world" }
function ConvertTo-Pair([string]$text) {
  $v = [double[]]($text -split "[:,]")
  if ($v.Count -ne 2 -or $v[0] -lt 0 -or $v[1] -lt 0) { throw "'$text': want move:load seconds, e.g. 2:4" }
  , $v
}
$pairs = @(foreach ($s in $Sweep) { , (ConvertTo-Pair $s) })
$passPairs = @(foreach ($s in $Passes) { , (ConvertTo-Pair $s) })
$ref = ConvertTo-Pair $Reference
if ($Sweep.Count -or $Passes.Count -or $Reload) { $Variants = @("base") }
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
$old = @()
foreach ($cf in $CamerasFrom) {
  $from = (Resolve-Path $cf).Path
  if ((Split-Path $from -Parent).TrimEnd('\') -eq $out.TrimEnd('\')) {
    throw "-CamerasFrom $cf is in experiments\$Name itself, which this run would clear: name the new run differently"
  }
  $one = Get-Content $from -Raw | ConvertFrom-Json
  if ($one.level -ne $Level) { throw "-CamerasFrom $cf is a spec for level '$($one.level)', not '$Level'" }
  $old += $one
}
$cams = @(
  foreach ($o in $old) {
    foreach ($c in $o.cameras) { [ordered]@{ id = $c.id; location_cm = @($c.location_cm); pitch = $c.pitch; yaw = $c.yaw } }
  }
  foreach ($c in $Camera) {
    $id, $nums = $c -split "=", 2
    $v = [double[]]($nums -split ",")
    if ($v.Count -ne 5) { throw "-Camera '$c': want id=x,y,z,pitch,yaw" }
    [ordered]@{ id = $id; location_cm = @($v[0], $v[1], $v[2]); pitch = $v[3]; yaw = $v[4] }
  }
)
if ($old.Count) { $Viewpoints = @($old | ForEach-Object { $_.viewpoints } | Where-Object { $_ }) + @($Viewpoints) }
$ids = @($Viewpoints) + @($cams | ForEach-Object { $_.id })
$dup = $ids | Group-Object | Where-Object Count -gt 1 | ForEach-Object Name
if ($dup) { throw "views named twice (their shots would overwrite each other): $($dup -join ', ')" }
if (Test-Path $out) { Remove-Item -Recurse -Force $out }  # only once everything above has been accepted
New-Item -ItemType Directory -Force $out | Out-Null
$spec = [ordered]@{ name = $Name; level = $Level; viewpoints = @($Viewpoints); cameras = @($cams);
                    variants = @($Variants); settle_s = $SettleSeconds; out_dir = $out; timeout_min = $TimeoutMinutes }
if ($Sweep.Count) { $spec.sweep = $pairs; $spec.reference = $ref; $spec.pre_s = $PreSeconds }
if ($Passes.Count) { $spec.passes = $passPairs }
if ($Play) { $spec.play = $true }
if ($Reload) { $spec.reload = $Reload }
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
