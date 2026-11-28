# Waits for the running backfill (by PID), re-runs phase A once to retry failed pages, then runs phase B.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\chain_backfill.ps1 -WaitPid <pid>
# All steps are resumable; logs go to logs\.
param([int]$WaitPid = 0)

Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONUNBUFFERED = "1"
$chainLog = "logs\chain_backfill.log"
function Log($msg) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $msg" | Out-File -Append -Encoding utf8 $chainLog }

function Run-Backfill($label, $start, $end, $step = 1) {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    Log "starting $label ($start -> $end, every $step day(s)), log logs\backfill_$($label)_$stamp.log"
    $p = Start-Process -FilePath "uv" -ArgumentList @("run","--no-sync","python","backend/django_core/manage.py","ingest_amis","--mode","backfill","--start",$start,"--end",$end,"--step-days","$step") `
        -WorkingDirectory (Get-Location) -WindowStyle Hidden -PassThru -Wait `
        -RedirectStandardOutput "logs\backfill_$($label)_$stamp.out.log" -RedirectStandardError "logs\backfill_$($label)_$stamp.log"
    Log "$label finished with exit code $($p.ExitCode)"
}

if ($WaitPid -gt 0) {
    Log "waiting for PID $WaitPid"
    try { Wait-Process -Id $WaitPid -ErrorAction Stop } catch { Log "PID $WaitPid not running" }
    Log "PID $WaitPid ended"
}
Run-Backfill "A_retry" "2019-01-01" "2026-11-26"   # skips parsed pages; retries failed ones
Run-Backfill "B_weekly" "2008-01-01" "2018-12-26" 7   # weekly sample of older history (MVP); daily gaps can be filled later
Log "chain complete"

