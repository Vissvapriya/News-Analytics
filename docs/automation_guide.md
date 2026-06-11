# Automation Setup Guide
## GenAI-Powered Indian News Intelligence Platform — Stage 4

---

## Architecture

```
Windows Task Scheduler
        |
        | (every 2 hours)
        v
automation/run_ingestion.py
        |
        |-- ProcessLock (ingestion.lock)
        |       └── Skip if already running
        |
        |-- RunTracker.start()
        |       └── INSERT ingestion_runs (status=running)
        |
        |-- ingestion/ingest_news.py
        |       ├── NewsAPIClient
        |       ├── GNewsClient
        |       └── NewsDataClient
        |
        |-- RunTracker.complete() / .fail()
        |       └── UPDATE ingestion_runs (status=success|failed)
        |
        └── ProcessLock.release()
```

---

## Files Created

| File | Purpose |
|---|---|
| `automation/run_ingestion.py` | Scheduler entry point |
| `automation/lock.py` | Process lock — prevents duplicate runs |
| `automation/run_tracker.py` | Writes run records to `ingestion_runs` |
| `automation/check_runs.py` | CLI monitor for run history |
| `automation/setup_scheduler.ps1` | One-command Task Scheduler registration |
| `sql/ingestion_runs.sql` | Execution tracking table DDL |

---

## Database Table: `ingestion_runs`

Every execution writes one row:

| Column | Description |
|---|---|
| `run_id` | UUID — unique per execution |
| `started_at` | UTC timestamp when run began |
| `finished_at` | UTC timestamp when run ended |
| `status` | `running` / `success` / `failed` / `skipped` |
| `triggered_by` | `scheduler` or `manual` |
| `newsapi_count` | Articles fetched from NewsAPI |
| `gnews_count` | Articles fetched from GNews |
| `newsdata_count` | Articles fetched from NewsData |
| `total_inserted` | Net new rows inserted into `raw_news` |
| `duration_s` | Wall-clock seconds |
| `error_message` | Full traceback if `status=failed` |

---

## Setup Instructions

### Step 1 — Register the Task (run once as Administrator)

Open PowerShell as Administrator:

```powershell
cd "D:\GenAI Powered News Analytics Pipeline"
powershell -ExecutionPolicy Bypass -File automation\setup_scheduler.ps1
```

This registers a task named `GenAI_NewsIngestion` that runs every 2 hours.

---

### Step 2 — Verify the task was registered

```powershell
Get-ScheduledTask -TaskName "GenAI_NewsIngestion"
```

---

### Step 3 — Run immediately to test

```powershell
Start-ScheduledTask -TaskName "GenAI_NewsIngestion"
```

Then check results:

```bash
call .venv\Scripts\activate.bat
python automation/check_runs.py
```

---

## Manual Execution (without scheduler)

```bash
call .venv\Scripts\activate.bat
python automation/run_ingestion.py
```

---

## Monitor Run History

```bash
# Last 10 runs
python automation/check_runs.py

# Last 25 runs
python automation/check_runs.py --limit 25

# Failed runs only
python automation/check_runs.py --status failed

# Today's runs only
python automation/check_runs.py --today
```

---

## Log Files

| File | Contains |
|---|---|
| `logs/app.log` | General application logs (rotating, 10MB x 5) |
| `logs/ingestion.log` | Ingestion + automation logs (rotating, 10MB x 7) |
| `logs/ingestion.lock` | Process lock file (deleted after each run) |

---

## Duplicate Execution Prevention

The `ProcessLock` writes the current PID to `logs/ingestion.lock`.

If the scheduler fires again before the previous run finishes:
1. Lock file is found with a live PID
2. New execution logs a warning and exits with code `0`
3. A `skipped` row is written to `ingestion_runs`
4. Task Scheduler does not retry (exit code 0 = success)

Stale locks (from crashed processes) are auto-cleared by PID liveness check.

---

## Changing the Schedule

Edit `automation/setup_scheduler.ps1`:

```powershell
$IntervalHours = 2   # change to 1 for hourly, 3 for every 3 hours
```

Then re-run the setup script to re-register.

Or change directly in Task Scheduler GUI:
`Task Scheduler > Task Scheduler Library > GenAI_NewsIngestion > Properties > Triggers`

---

## Disabling / Removing

```powershell
# Disable (keeps the task, won't fire)
Disable-ScheduledTask -TaskName "GenAI_NewsIngestion"

# Re-enable
Enable-ScheduledTask -TaskName "GenAI_NewsIngestion"

# Remove permanently
Unregister-ScheduledTask -TaskName "GenAI_NewsIngestion" -Confirm:$false
```
