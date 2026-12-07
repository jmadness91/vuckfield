<#
.SYNOPSIS
  Set up (or re-create) a lane's own working copy for a parallel Claude Code session (D31).
.EXAMPLE
  world-builder\new_lane.ps1 buildings     # -> c:\source\vuckfield-buildings on branch lane/buildings
.NOTES
  A lane is a git worktree next to this checkout, on branch lane/<lane>, starting at origin/main. It gets its own
  pipeline venv and build/ (lanes run different code), and shares this checkout's data/cache (1.5 GB of downloads;
  the Environment Agency throttles repeats) through a directory junction. Keep this checkout: it holds the cache.
  Then open the folder in VS Code (or run `claude` in it): the session-start hook prints STATE.md and the lane file.
#>
param([Parameter(Mandatory)][string]$Lane)
$ErrorActionPreference = "Stop"
$main = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not (Test-Path (Join-Path $main "world-builder\lanes\$Lane.md"))) {
  throw "no world-builder\lanes\$Lane.md: a lane needs its state file first (and a row in STATE.md)"
}
$dir = Join-Path (Split-Path $main) "vuckfield-$Lane"

git -C $main fetch origin
if (-not (Test-Path $dir)) {
  git -C $main worktree add -B "lane/$Lane" $dir origin/main
  if ($LASTEXITCODE -ne 0) { throw "git worktree add failed" }
}

$cache = Join-Path $dir "data\cache"
if (-not (Test-Path $cache)) {
  New-Item -ItemType Directory -Force (Join-Path $dir "data") | Out-Null
  New-Item -ItemType Junction -Path $cache -Target (Join-Path $main "data\cache") | Out-Null
}

$venv = Join-Path $dir "pipeline\.venv"
if (-not (Test-Path (Join-Path $venv "Scripts\python.exe"))) {
  $cfg = Get-Content (Join-Path $main "pipeline\.venv\pyvenv.cfg")
  $base = ($cfg | Select-String '^executable = (.*)$').Matches[0].Groups[1].Value
  & $base -m venv $venv
  & (Join-Path $venv "Scripts\python.exe") -m pip install -q -e "$(Join-Path $dir 'pipeline')[dev]"
  if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
}
Write-Host "lane $Lane ready: $dir (branch lane/$Lane). Open it in VS Code, or run claude there."
