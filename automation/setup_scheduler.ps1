# =============================================================
# automation/setup_scheduler.ps1
# =============================================================
# Registers THREE Windows Scheduled Tasks:
#   1. GenAI_NewsIngestion   (every 2h, HH:00)
#   2. GenAI_NewsCleaning    (every 2h, HH:30)
#   3. GenAI_NewsEnrichment  (every 2h, HH:61)
#
# Run as Administrator:
#   powershell -ExecutionPolicy Bypass -File automation\setup_scheduler.ps1
# =============================================================

$ProjectRoot        = "D:\GenAI Powered News Analytics Pipeline"
$PythonExe          = "$ProjectRoot\.venv\Scripts\python.exe"
$IngestionScript    = "$ProjectRoot\automation\run_ingestion.py"
$CleaningScript     = "$ProjectRoot\automation\run_cleaning.py"
$EnrichmentScript   = "$ProjectRoot\automation\run_enrichment.py"
$IngestionTaskName  = "GenAI_NewsIngestion"
$CleaningTaskName   = "GenAI_NewsCleaning"
$EnrichmentTaskName = "GenAI_NewsEnrichment"
$IntervalHours      = 2

Write-Host ""
Write-Host "======================================================"
Write-Host "  GenAI News Platform - Task Scheduler Setup"
Write-Host "======================================================"

if (-not (Test-Path $PythonExe))        { Write-Host "[ERROR] Python not found: $PythonExe"; exit 1 }
if (-not (Test-Path $IngestionScript))  { Write-Host "[ERROR] Not found: $IngestionScript"; exit 1 }
if (-not (Test-Path $CleaningScript))   { Write-Host "[ERROR] Not found: $CleaningScript"; exit 1 }
if (-not (Test-Path $EnrichmentScript)) { Write-Host "[ERROR] Not found: $EnrichmentScript"; exit 1 }

$RepeatInterval = (New-TimeSpan -Hours $IntervalHours)
$Principal      = New-ScheduledTaskPrincipal `
    -UserId    ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) `
    -LogonType Interactive `
    -RunLevel  Highest

# ── INGESTION TASK ────────────────────────────────────────────
$existing = Get-ScheduledTask -TaskName $IngestionTaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $IngestionTaskName -Confirm:$false -ErrorAction SilentlyContinue
}

$IngestionStart   = (Get-Date).AddMinutes(1)
$IngestionAction  = New-ScheduledTaskAction `
    -Execute $PythonExe -Argument $IngestionScript -WorkingDirectory $ProjectRoot
$IngestionTrigger = New-ScheduledTaskTrigger `
    -Once -At $IngestionStart `
    -RepetitionInterval $RepeatInterval
$IngestionSettings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1)

Register-ScheduledTask `
    -TaskName  $IngestionTaskName `
    -Action    $IngestionAction `
    -Trigger   $IngestionTrigger `
    -Settings  $IngestionSettings `
    -Principal $Principal `
    -Force | Out-Null

Write-Host "  [OK] $IngestionTaskName -> $IngestionStart, every ${IntervalHours}h"

# ── CLEANING TASK ─────────────────────────────────────────────
$existing = Get-ScheduledTask -TaskName $CleaningTaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $CleaningTaskName -Confirm:$false -ErrorAction SilentlyContinue
}

$CleaningStart   = (Get-Date).AddMinutes(31)
$CleaningAction  = New-ScheduledTaskAction `
    -Execute $PythonExe -Argument $CleaningScript -WorkingDirectory $ProjectRoot
$CleaningTrigger = New-ScheduledTaskTrigger `
    -Once -At $CleaningStart `
    -RepetitionInterval $RepeatInterval
$CleaningSettings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1)

Register-ScheduledTask `
    -TaskName  $CleaningTaskName `
    -Action    $CleaningAction `
    -Trigger   $CleaningTrigger `
    -Settings  $CleaningSettings `
    -Principal $Principal `
    -Force | Out-Null

Write-Host "  [OK] $CleaningTaskName  -> $CleaningStart, every ${IntervalHours}h"

# ── ENRICHMENT TASK ───────────────────────────────────────────
$existing = Get-ScheduledTask -TaskName $EnrichmentTaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $EnrichmentTaskName -Confirm:$false -ErrorAction SilentlyContinue
}

$EnrichmentStart   = (Get-Date).AddMinutes(61)
$EnrichmentAction  = New-ScheduledTaskAction `
    -Execute $PythonExe -Argument $EnrichmentScript -WorkingDirectory $ProjectRoot
$EnrichmentTrigger = New-ScheduledTaskTrigger `
    -Once -At $EnrichmentStart `
    -RepetitionInterval $RepeatInterval
$EnrichmentSettings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2)

Register-ScheduledTask `
    -TaskName  $EnrichmentTaskName `
    -Action    $EnrichmentAction `
    -Trigger   $EnrichmentTrigger `
    -Settings  $EnrichmentSettings `
    -Principal $Principal `
    -Force | Out-Null

Write-Host "  [OK] $EnrichmentTaskName -> $EnrichmentStart, every ${IntervalHours}h"

# ── SUMMARY ───────────────────────────────────────────────────
Write-Host ""
Write-Host "  Pipeline Schedule:"
Write-Host "    HH:00  Ingestion   (APIs -> raw_news)"
Write-Host "    HH:30  Cleaning    (raw_news -> clean_news)"
Write-Host "    HH:61  Enrichment  (clean_news -> news_enriched)"
Write-Host ""
Write-Host "  Run now:"
Write-Host "    Start-ScheduledTask -TaskName '$IngestionTaskName'"
Write-Host "    Start-ScheduledTask -TaskName '$CleaningTaskName'"
Write-Host "    Start-ScheduledTask -TaskName '$EnrichmentTaskName'"
Write-Host ""
Write-Host "  Check status:"
Write-Host "    Get-ScheduledTaskInfo -TaskName '$IngestionTaskName'"
Write-Host "    Get-ScheduledTaskInfo -TaskName '$CleaningTaskName'"
Write-Host "    Get-ScheduledTaskInfo -TaskName '$EnrichmentTaskName'"
Write-Host "======================================================"
