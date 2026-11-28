# Waits for the backfill chain (by PID), then runs the Sprint 2 notebooks headless, in order.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\run_official_notebooks.ps1 -WaitPid <chain pid>
# Executed copies + outputs: artifacts\notebook_runs\<notebook>\<timestamp>\ ; this script logs to logs\official_notebooks.log
param([int]$WaitPid = 0)

Set-Location (Split-Path $PSScriptRoot -Parent)
$log = "logs\official_notebooks.log"
function Log($msg) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $msg" | Out-File -Append -Encoding utf8 $log }

if ($WaitPid -gt 0) {
    Log "waiting for backfill chain PID $WaitPid"
    try { Wait-Process -Id $WaitPid -ErrorAction Stop } catch { Log "PID $WaitPid not running" }
}
Log "backfill chain ended; starting notebooks"

$notebooks = @(
    @{ name = "02_historical_data_ingestion"; group = $null },
    @{ name = "03_data_quality_profiling";    group = $null },
    @{ name = "04_cleaning_and_normalization"; group = $null },
    @{ name = "06_pyspark_etl_experiment";    group = "spark" }
)
foreach ($nb in $notebooks) {
    $uvArgs = @("run", "--no-sync")
    if ($nb.group) { $uvArgs += @("--group", $nb.group) }
    $uvArgs += @("python", "scripts/run_notebook.py", "notebooks/data_engineering/$($nb.name).ipynb", "--timeout", "1800")
    Log "running $($nb.name)"
    $p = Start-Process -FilePath "uv" -ArgumentList $uvArgs -WorkingDirectory (Get-Location) -WindowStyle Hidden -PassThru -Wait `
        -RedirectStandardOutput "logs\nb_$($nb.name).out.log" -RedirectStandardError "logs\nb_$($nb.name).err.log"
    Log "$($nb.name) exit code $($p.ExitCode)"
}
Log "all notebooks done"

