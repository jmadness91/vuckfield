<#
.SYNOPSIS
  Build and verify Vuckfield region levels in Unreal without clicking anything, and screenshot every
  viewpoint. Prints each verdict and where the screenshots are.
.EXAMPLE
  unreal\Scripts\build_headless.ps1 -Quick                  # tier 2 (#103): the world level only, per batch
  unreal\Scripts\build_headless.ps1 -Full                   # tier 3: everything, daily; diffs against the last full
  unreal\Scripts\build_headless.ps1 -Changed                # re-check only what changed since the last pass (D47)
  unreal\Scripts\build_headless.ps1 -Rebuild                # -Full, with every region rebuilt by the pipeline
  unreal\Scripts\build_headless.ps1 -Regions town-centre    # one region
  unreal\Scripts\build_headless.ps1 -NoScreenshots          # build + verify only (about a minute)
.NOTES
  Tiers (#103): tier 1 is pipeline\tests\test_unreal_contract.py, every push, no Unreal.
  -Quick: the pipeline as -Changed does; in the editor the world level only: the regions it lacks imported again, the
  placement and map checks, the world viewpoints near them (D57's selection), one 150 m smoke walk; no region level,
  no region shot. Recorded as quick-verified (verified.json "quick" and "level"), never as a full or changed run.
  -Full: every region level and the world, every shot and walk (walks at 5x, a failure walked again at 3x), then a
  screenshot-diff report against the last full run (reports\full-<sha>\) and that run's baseline replaced.
  -Quick, -Full and -Changed start the editor BEFORE the pipeline: it shoots the committed cameras' befores on the
  world level as last verified (world-builder\cameras\*.json, unreal\Scripts\cameras.py), imports each region the
  pipeline finishes, and goes on when the plan is made (go.json). Afterwards the same cameras' afters are paired:
  unreal\Saved\Vuckfield\pairs\<file stem>-<sha>\ with a diff % and a stub captions.txt.
  Regions missing from build/regions are built by the pipeline first (-Rebuild rebuilds all of them; the tiers and
  -Changed rebuild those whose build is stale by its own record, build/regions/<id>/inputs.json, as
  `python -m vuckfield build changed` does: #122, D108.2), -Jobs at a time; the world is joined again after.
  -Changed (D47, check_plan.py): a region whose outputs equal those of the last passing run is carried over; a changed
  one is re-checked in its own level; the world level is rebuilt, and in it only the viewpoints and walks near a
  changed region are shot and walked again (D57); nothing changed, no further editor work. Any change to the Unreal
  side, or the engine, or a last full check over 24 h old, makes it a full check.
  Each run records its step for the other lanes (D108.12): `pushq.py check pipeline` at its start (with $PID,
  the PowerShell that runs it: the lane's background run has its own, so a record whose run is gone is stale),
  `check unreal` when the pipeline step ends, `check end` on every way out; `pushq.py status` says what may run beside
  it.
  A complete passing run is recorded in unreal\Saved\Vuckfield\verified.json.
  An editor window appears and closes itself when done (hard limit: -TimeoutMinutes, 120; the run gives up at 110).
  Outputs in unreal\Saved\Vuckfield\: report_<region>.json, screenshots\<region>\<viewpoint>.png, automation.json,
  plan.json, prestart.json, cameras\, pairs\, reports\. Editor log: unreal\Saved\Logs\Vuckfield.log.
  PASS means placement, scale, orientation, heights, materials and ground under street viewpoints are
  right. Whether it LOOKS right is for a human (or Claude) looking at the screenshots.
#>
param(
  [string[]]$Regions = @(),
  [switch]$NoScreenshots,
  [switch]$NoWalks,
  [ValidateSet("sprint", "walk")][string]$WalkPace = "sprint",
  [string]$Engine = "",
  [int]$TimeoutMinutes = 120,
  [switch]$Rebuild,
  [switch]$Changed,
  [switch]$Quick,
  [switch]$Full,
  [int]$Jobs = 4  # 4: 10.3 min with the editor alongside (351174a); 3: 15.0 (2fedd7e), nine regions on two slots
)
$ErrorActionPreference = "Stop"
if (@($Quick, $Full, $Changed, $Rebuild | Where-Object { $_ }).Count -gt 1) { throw "one of -Quick, -Full, -Changed, -Rebuild" }
if (($Quick -or $Full -or $Changed) -and $Regions.Count) { throw "-Quick, -Full and -Changed work out the regions themselves; not with -Regions" }
if (Get-Process UnrealEditor -ErrorAction SilentlyContinue) { throw "an Unreal editor is already running; one run at a time" }
$tier = if ($Quick) { "quick" } elseif ($Full -or ($Rebuild -and -not $Regions.Count)) { "full" } elseif ($Changed) { "changed" } else { "" }
$stream = [bool]$tier
$t0 = Get-Date
$project = (Resolve-Path (Join-Path $PSScriptRoot "..\Vuckfield.uproject")).Path
$script = (Join-Path $PSScriptRoot "build_headless.py")
$planner = (Join-Path $PSScriptRoot "check_plan.py")
$reporter = (Join-Path $PSScriptRoot "shots_report.py")
if (-not $Engine) {
  $Engine = Get-ChildItem "C:\Program Files\Epic Games" -Directory -Filter "UE_5.*" -ErrorAction SilentlyContinue |
    Sort-Object { [version]($_.Name -replace '^UE_', '') } | Select-Object -Last 1 -ExpandProperty FullName
}
$exe = Join-Path $Engine "Engine\Binaries\Win64\UnrealEditor.exe"
if (-not (Test-Path $exe)) { throw "UnrealEditor.exe not found; pass -Engine 'C:\path\to\UE_5.x'" }
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$py = Join-Path $repo "pipeline\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
$saved = Join-Path $PSScriptRoot "..\Saved"
$vf = Join-Path $saved "Vuckfield"
$summary = Join-Path $vf "automation.json"
# Keep rendering at full rate when the editor window is not in front.
$noThrottle = "-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False"
$uargs = @("`"$project`"", "`"-ExecCmds=py $script`"", "-unattended", "-nosplash", "-NoSound", "`"$noThrottle`"")
if ($NoScreenshots) { $uargs += "-VuckfieldNoShots" }
if ($NoWalks) { $uargs += "-VuckfieldNoWalks" }
$uargs += "-VuckfieldWalkPace=$WalkPace"
$p = $null
$editorStart = $null
$released = -not $stream  # a streamed editor waits for go.json: until it is written, the editor must be released here

# D108.12: the check's step for the other lanes (`pushq.py status` says what may run beside it): the pipeline step
# from here, the Unreal step once the pipeline ends, and its end on every way out (the finally at the bottom: Stop-Run,
# exit, an error, Ctrl+C, the normal end). A failed record never stops the run, nor changes its exit code.
$pushq = Join-Path $repo "world-builder\pushq.py"
$tierName = if ($Quick) { "Quick" } elseif ($Full) { "Full" } elseif ($Changed) { "Changed" } elseif ($Rebuild) { "Rebuild" } elseif ($Regions.Count) { "Regions" } else { "Plain" }
$sha = try { & git -C $repo rev-parse --short HEAD } catch { $null }
if (-not $sha) { $sha = "unknown" }
function Set-CheckStep([string]$phase) {
  $keep = $global:LASTEXITCODE
  $a = @("-I", $pushq, "check", $phase)
  if ($phase -eq "pipeline") { $a += @("--tier", $tierName, "--sha", "$sha", "--pid", "$PID") }  # kept for later steps
  try { & $py @a; if ($LASTEXITCODE -ne 0) { Write-Host "WARNING: pushq.py check $phase said $LASTEXITCODE" } }
  catch { Write-Host "WARNING: pushq.py check $phase failed: $_" }
  $global:LASTEXITCODE = $keep
}

function Stop-Run([string]$why, [int]$code) {
  # The editor, if started, finishes its befores and quits on go.json's abort; it is never left running.
  if ($p -and -not $script:released) {
    & $py $planner go --abort $why
    $script:released = $true
    if (-not $p.WaitForExit(15 * 60 * 1000)) { Stop-Process -Id $p.Id -Force; Write-Host "(editor did not exit; stopped)" }
  }
  Write-Host $why
  exit $code
}

Set-CheckStep pipeline
try {
  try {
    if ($stream) {
      # Before the pipeline (#103): which camera befores to shoot on the world level as it stands, which imports to reuse.
      $pre = @("prestart", "--engine", $Engine)
      if ($tier -eq "full") { $pre += "--full" } elseif ($tier -eq "quick") { $pre += "--quick" }
      & $py $planner @pre
      if ($LASTEXITCODE -ne 0) { throw "check_plan.py prestart failed" }
      if ($tier -eq "quick") {  # the world shots as this run finds them: a quick run's diff report is against these
        $lc = (Get-Content (Join-Path $vf "prestart.json") -Raw | ConvertFrom-Json).level_commit
        & $py $reporter keep --into (Join-Path $vf "previous") --only world "--commit=$lc"
      }
      if (Test-Path $summary) { Remove-Item $summary }
      Write-Host "Running $exe (before the pipeline: befores, then imports as regions are built) ..."
      # -VuckfieldParent: if this script dies before go.json, the editor calls the run off instead of waiting 110 min.
      $p = Start-Process -FilePath $exe -ArgumentList (($uargs + "-VuckfieldStream", "-VuckfieldParent=$PID") -join " ") -PassThru
      $editorStart = Get-Date
    }

    # Regions are built locally (D17), several at once; check_plan.py says which and why.
    $pargs = @("pipeline", "--jobs", $Jobs) + $Regions
    if ($Rebuild) { $pargs += "--force" } elseif (-not $stream) { $pargs += "--missing" }
    & $py $planner @pargs
    if ($LASTEXITCODE -ne 0) { Stop-Run "pipeline build failed (logs: unreal\Saved\Vuckfield\pipeline\<region>.log)" 1 }
    # Rejoin the world every run (under a second), so a changed world.json or region is never seen stale.
    if (Test-Path (Join-Path $repo "world.json")) {
      Push-Location (Join-Path $repo "pipeline"); & $py -m vuckfield world | Out-Null; $code = $LASTEXITCODE; Pop-Location
      if ($code -ne 0) { Stop-Run "pipeline world build failed (python -m vuckfield world says why)" 1 }
      # The coarse ground round the world (#17); seconds once its DTM is cached. Without it (e.g. the EA is down) the
      # world still builds, with the void past its edge; a stale one could cover a newly added region, so it goes.
      Push-Location (Join-Path $repo "pipeline"); & $py -m vuckfield surround | Out-Null; $code = $LASTEXITCODE; Pop-Location
      if ($code -ne 0) {
        Remove-Item (Join-Path $repo "build/world/surround.*") -ErrorAction SilentlyContinue
        Write-Host "WARNING: no surround (python -m vuckfield surround says why); the world is built without it"
      }
    }
    $tPipeline = Get-Date
    Set-CheckStep unreal  # D108.12: the levels, shots and walks from here

    # What Unreal must re-check (D47): everything, unless -Changed or -Quick.
    $qargs = @("plan", "--engine", $Engine, "--pace", $WalkPace) + $Regions
    if ($tier -eq "quick") { $qargs += "--quick" } elseif ($tier -ne "changed") { $qargs += "--full" }
    if ($stream) { $qargs += "--afters" }  # prestart.json is this run's: the cameras' afters (#139)
    & $py $planner @qargs
    if ($LASTEXITCODE -ne 0) { Stop-Run "check_plan.py plan failed" 1 }
    $plan = Get-Content (Join-Path $vf "plan.json") -Raw | ConvertFrom-Json
    if ($plan.mode -eq "nothing") {
      $msg = "pipeline {0:N1} min; nothing to check`nAUTOMATION: NOTHING CHANGED (every region and the world as last " +
             "verified; see plan above)"
      Stop-Run ($msg -f ($tPipeline - $t0).TotalMinutes) 0
    }
    if ($p -and $p.HasExited) { Stop-Run "the editor quit before the plan was made (exit $($p.ExitCode)); see $saved\Logs\Vuckfield.log" 1 }
    # The record forgets what this run rebuilds: if it then fails, those levels are not vouched for (D47).
    & $py $planner begin
    if ($LASTEXITCODE -ne 0) { Stop-Run "check_plan.py begin failed" 1 }
    if ($p) {
      & $py $planner go
      if ($LASTEXITCODE -ne 0) { Stop-Run "check_plan.py go failed" 1 }
      $released = $true
    } else {
      if (Test-Path $summary) { Remove-Item $summary }
      Write-Host "Running $exe ..."
      $p = Start-Process -FilePath $exe -ArgumentList (($uargs + "-VuckfieldPlan") -join " ") -PassThru
      $editorStart = Get-Date
    }
  } finally {
    # Stopped (Ctrl+C, an error) between starting the editor and go.json: release it rather than leave it waiting.
    if ($p -and -not $released -and -not $p.HasExited) {
      & $py $planner go --abort "the script stopped before the plan was made"
      Write-Host "(the editor was told to stop: go.json abort)"
    }
  }
  $left = [math]::Max(1, $TimeoutMinutes - ((Get-Date) - $editorStart).TotalMinutes)
  if (-not $p.WaitForExit([int]($left * 60 * 1000))) {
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
    foreach ($w in $r.Value.walks) {
      $how = if ($w.fast_try) { ", failed at x$($w.fast_try.dilation) first" } else { "" }
      Write-Host ("  walk {0}: {1} ({2} of {3} m, x{4}{5}{6})" -f $w.id, $(if ($w.ok) { "PASS" } else { "FAIL" }), $w.reached_m, $w.length_m, $w.dilation, $how, $(if ($w.reason) { ", " + $w.reason } else { "" }))
    }
    if ($r.Value.walked_in_world) { Write-Host ("  walked in the world: {0}" -f ($r.Value.walked_in_world -join ", ")) }
    if ($r.Value.devtools) {  # #168: the testing tools' selftest, after the world's walks; it counts in the verdict
      $d = $r.Value.devtools
      $bad = @($d.checks | Where-Object { -not $_.ok } | ForEach-Object { $_.check })
      $why = $(if ($bad.Count) { "; failed: " + ($bad -join ", ") } else { "" }) +
             $(if ($d.error) { "; " + @($d.error.Trim() -split "`n")[-1] } else { "" })
      Write-Host ("  testing tools: {0} ({1} checks{2})" -f $(if ($d.ok) { "PASS" } else { "FAIL" }), @($d.checks).Count, $why)
    }
    foreach ($shot in $r.Value.screenshots) { Write-Host ("  {0,-22} {1}" -f $shot.id, ($(if ($shot.ok) { $shot.file } else { "MISSING" }))) }
  }
  foreach ($c in @($plan.carry.PSObject.Properties)) {
    Write-Host ("{0}: CARRIED OVER (outputs as verified on {1})" -f $c.Name, $c.Value.commit)
  }
  if ($s.cameras) {
    foreach ($which in "before", "after") {
      if (-not $s.cameras.$which) { continue }  # none shot (befores kept): no phantom line for a missing key
      foreach ($f in @($s.cameras.$which.PSObject.Properties)) {
        $ok = @($f.Value | Where-Object { $_.ok }).Count
        Write-Host ("cameras {0} {1}: {2} of {3} shot" -f $f.Name, $which, $ok, @($f.Value).Count)
      }
    }
  }
  if ($s.stream_128) {  # #128's diagnostic (automation._stream_diagnostic): read against the run's own world shot
    $d = $s.stream_128
    foreach ($n in "again", "fully-loaded") {
      Write-Host ("stream-128 {0} {1}: {2}" -f $d.view, $n, $(if ($d.shots.$n) { $d.shots.$n } else { "NOT SHOT" }))
    }
    Write-Host ("stream-128 r.Streaming.FullyLoadUsedTextures: was {0}, forced {1}, set back {2}" -f $d.cvar_was, $d.cvar_forced, $d.cvar_after)
    if ($d.error) { Write-Host ("stream-128: {0} (a diagnostic: the run goes on)" -f $d.error) }
  }
  if ($s.preimported) { Write-Host ("pre-imported while the pipeline built: {0}" -f ($s.preimported -join ", ")) }
  # The world's PASS does not need the surround (#17): say whether it is there, so a check never claims it silently.
  $rw = Join-Path $vf "report_world.json"
  if ($s.world -and (Test-Path $rw)) {
    $sur = (Get-Content $rw -Raw | ConvertFrom-Json).surround
    Write-Host ("surround: {0}" -f $(if ($sur) { "$($sur.triangles) triangles, rings $($sur.rings -join ' / ') m" } else { "NONE (python -m vuckfield surround)" }))
  }
  if ($s.imports) { Write-Host ("imports: {0} imported, {1} reused" -f $s.imports.imported, $s.imports.reused) }
  # D128.1: the viewport's screen percentage the shots were taken at, and what this session had before the pin
  if ($s.screen_percentage) { Write-Host ("screen percentage (was, pinned): {0}" -f ($s.screen_percentage | ConvertTo-Json -Compress)) }
  $editorFrom = $editorStart
  Write-Host ("time: pipeline {0:N1} min, Unreal {1:N1} min{2}, total {3:N1} min" -f ($tPipeline - $t0).TotalMinutes,
    ($tUnreal - $editorFrom).TotalMinutes, $(if ($stream) { " (started with the pipeline)" } else { "" }), ($tUnreal - $t0).TotalMinutes)
  if ($s.error) { Write-Host "ERROR: $($s.error)" }
  # Pairs whatever the verdict (they help with a FAIL too); a camera file is done only once a passing run records it.
  if ($stream -and -not $NoScreenshots) { & $py $reporter cameras --sha $plan.commit }
  if ($s.verdict -ne "PASS") { Write-Host "AUTOMATION: $($s.verdict) ($($plan.mode))"; exit 1 }
  if ($NoScreenshots -or $NoWalks) {
    Write-Host "AUTOMATION: PASS ($($plan.mode)), NOT RECORDED as verified: screenshots or walks were skipped"; exit 0
  }
  & $py $planner record
  if ($LASTEXITCODE -ne 0) { Write-Host "AUTOMATION: PASS ($($plan.mode)), NOT RECORDED (above): do not claim it"; exit 3 }
  # D149.1: the editor left earlier runs' import folders (deleting them there took 25-33 s a folder): gone on disk now
  & $py $planner prune
  if ($LASTEXITCODE -ne 0) {
    Write-Host "WARNING: earlier import folders not pruned (above): check_plan.py prune with no editor open, or the next full"
    $global:LASTEXITCODE = 0  # the run passed and is recorded: a caller reading the exit code must not see a failure
  }
  # The world's walks and viewpoints carried over (D57), named once the record holds them, so a check never claims
  # them silently (a failed or unrecorded run carries nothing: `begin` voided the world's record).
  if ($s.world -and $plan.world_carry) {
    # A quick run walks no world walk: it carries none either (D57's record keeps them, D89).
    foreach ($w in @($(if ($plan.mode -ne "quick") { $plan.world_carry.walks }))) {
      if ($w) { Write-Host ("world walk {0}: CARRIED OVER ({1} of {2} m, as verified on {3})" -f $w.id, $w.reached_m, $w.length_m, $w.commit) }
    }
    if ($plan.world_carry.shots) {
      $kept = @($plan.world_carry.shots.PSObject.Properties | ForEach-Object { $_.Name })
      if ($kept.Count) { Write-Host ("world viewpoints CARRIED OVER ({0}): {1}" -f $kept.Count, ($kept -join ", ")) }
    }
  }
  # The screenshot-diff report (#103): a full run against the last full one (whose baseline it then replaces), a quick
  # run's world shots against those it found.
  if ($plan.mode -eq "full" -and $tier -eq "full") {  # -Regions or -Changed going full shoot only part of the world
    $base = Join-Path $vf "baseline-full"
    & $py $reporter diff --reference $base --sha $plan.commit --name "full-$($plan.commit)"
    if ($LASTEXITCODE -eq 0 -and $s.screen_percentage.error) {
      # D128.1: shots in the session's own screen percentage are no baseline for the pinned runs after
      Write-Host "WARNING: baseline-full kept as it was: the screen percentage was not pinned ($($s.screen_percentage.error))"
    } elseif ($LASTEXITCODE -eq 0) {
      & $py $reporter keep --into $base --commit $plan.commit
      if ($LASTEXITCODE -ne 0) { Write-Host "WARNING: baseline-full not replaced (shots_report.py keep failed)" }
    } else { Write-Host "WARNING: no diff report (shots_report.py diff failed); baseline-full kept as it was" }
  } elseif ($plan.mode -eq "quick") {
    & $py $reporter diff --reference (Join-Path $vf "previous") --sha $plan.commit --only world --name "quick-$($plan.commit)"
    if ($LASTEXITCODE -ne 0) { Write-Host "WARNING: no diff report (shots_report.py diff failed)" }
  }
  Write-Host "AUTOMATION: PASS ($($plan.mode)$(if ($plan.mode -eq 'quick') { ', quick-verified' }))"
} finally {
  Set-CheckStep end
}
