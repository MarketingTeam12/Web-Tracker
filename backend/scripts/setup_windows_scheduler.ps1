<#
.SYNOPSIS
  Registers Windows Task Scheduler jobs for Website Tracker analytics synchronization.
  DO NOT RUN unless you are ready to activate recurring background sync on this machine.

.DESCRIPTION
  Schedules:
  - GA4:     every 6 hours
  - GTM:     every 12 hours
  - GSC:     every 12 hours
  - Clarity: once daily (only configured websites; respects 10 req/day/project quota)
#>
param(
    [switch]$Apply
)

$BackendDir = "C:\Users\Honey-023\Web-Tracker\backend"
$PythonExe  = "$BackendDir\.venv\Scripts\python.exe"
$ManagePy   = "$BackendDir\manage.py"

$Jobs = @(
    @{ Name = "WebTracker-Sync-GA4";     Args = "`"$ManagePy`" sync_analytics_snapshots --provider ga4 --stale-only --triggered-by scheduler";     IntervalHours = 6;  Start = "00:05" },
    @{ Name = "WebTracker-Sync-GTM";     Args = "`"$ManagePy`" sync_analytics_snapshots --provider gtm --stale-only --delay 3.0 --triggered-by scheduler"; IntervalHours = 12; Start = "00:15" },
    @{ Name = "WebTracker-Sync-GSC";     Args = "`"$ManagePy`" sync_analytics_snapshots --provider gsc --stale-only --triggered-by scheduler";     IntervalHours = 12; Start = "00:30" },
    @{ Name = "WebTracker-Sync-Clarity"; Args = "`"$ManagePy`" sync_analytics_snapshots --provider clarity --include-clarity --stale-only --triggered-by scheduler"; IntervalHours = 24; Start = "01:00" }
)

foreach ($job in $Jobs) {
    if (-not $Apply) {
        Write-Host "[DRY-RUN] $($job.Name) every $($job.IntervalHours)h at $($job.Start): $PythonExe $($job.Args)"
        continue
    }
    $action  = New-ScheduledTaskAction -Execute $PythonExe -Argument $job.Args -WorkingDirectory $BackendDir
    $trigger = New-ScheduledTaskTrigger -Once -At $job.Start -RepetitionInterval (New-TimeSpan -Hours $job.IntervalHours)
    Register-ScheduledTask -TaskName $job.Name -Action $action -Trigger $trigger -Description "Website Tracker Automated Sync ($($job.Name))" -Force | Out-Null
    Write-Host "Registered $($job.Name)"
}
