<#
.SYNOPSIS
  Build Vuckfield region levels in Unreal without clicking anything, and print each verdict.
.EXAMPLE
  unreal\Scripts\build_headless.ps1                       # every built region
  unreal\Scripts\build_headless.ps1 -Regions town-centre  # one region
.NOTES
  An editor window appears for a minute or two and closes itself. Full log: unreal\Saved\Vuckfield\headless.log
  Passing means every mesh landed in the right place, scale, orientation and height. It does NOT
  mean it looks right: textures and roofs still need a human in the editor.
#>
param(
  [string[]]$Regions = @(),
  [string]$Engine = ""
)
$ErrorActionPreference = "Stop"
$project = Resolve-Path (Join-Path $PSScriptRoot "..\Vuckfield.uproject")
if (-not $Engine) {
  $Engine = Get-ChildItem "C:\Program Files\Epic Games" -Directory -Filter "UE_5.*" -ErrorAction SilentlyContinue |
    Sort-Object { [version]($_.Name -replace '^UE_', '') } | Select-Object -Last 1 -ExpandProperty FullName
}
$exe = Join-Path $Engine "Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
if (-not (Test-Path $exe)) { throw "UnrealEditor-Cmd.exe not found; pass -Engine 'C:\path\to\UE_5.x'" }

$saved = Join-Path $PSScriptRoot "..\Saved\Vuckfield"
New-Item -ItemType Directory -Force $saved | Out-Null
$log = Join-Path $saved "headless.log"
$cmd = @($project, "-ExecutePythonScript=$(Join-Path $PSScriptRoot 'build_headless.py')",
         "-unattended", "-nosplash", "-stdout", "-FullStdOutLogOutput")
if ($Regions.Count) { $cmd += "-VuckfieldRegion=$($Regions -join ',')" }

Write-Host "Building with $exe ..."
& $exe @cmd *> $log
$lines = Select-String -Path $log -Pattern "VUCKFIELD BUILD .*: (PASS|FAIL)" | ForEach-Object { $_.Line -replace '^.*LogPython: ', '' }
if (-not $lines) { Write-Host "No verdict found; see $log"; exit 1 }
$lines | ForEach-Object { Write-Host $_ }
if ($lines -match ": FAIL") { exit 1 }
