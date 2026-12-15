param([string]$Out, [int]$Every = 120, [int]$Max = 75)
# Samples the PC's heavy jobs (venv pythons, Blender, Unreal) every $Every s, $Max times, appending to $Out.
for ($i = 0; $i -lt $Max; $i++) {
    $t = Get-Date -Format 'HH:mm:ss'
    $cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
    Add-Content -Path $Out -Value "== $t cpu $cpu %"
    Get-CimInstance Win32_Process |
        Where-Object { ($_.Name -eq 'python.exe' -and $_.CommandLine -match '\.venv') -or $_.Name -match 'blender|UnrealEditor' } |
        ForEach-Object {
            $c = ($_.CommandLine -replace '\s+', ' ')
            Add-Content -Path $Out -Value ("  {0} {1} {2}" -f $_.ProcessId, $_.Name, $c.Substring(0, [Math]::Min(220, $c.Length)))
        }
    Start-Sleep -Seconds $Every
}
