# ScholarGo — Global Scholarship Discovery, Eligibility & Readiness Platform

ScholarGo is an India-first scholarship discovery, side-by-side comparison, document-readiness, timezone-aware deadline tracking, and grounded AI assistance web application with a globally extensible schema and rule architecture. Built on Flask, SQLite, HTML, CSS, and vanilla JavaScript.

---

## Honest Product Scope & Current Catalogue Baseline

- **Current Catalogue Coverage (`backend/data/scholarships.json` & `backend/data/scholarships.csv`):** Contains **151** total records (**147 active** across **46 provider countries** and all **5 world regions**, **64 study destinations**, and **32 active currencies**, plus **4 archived** historical/aggregate/institutional records), spanning 12 government and private provider categories:
  - **Recorded Application Statuses (Active `147`):** `24` `open` (`record_status='verified_open'`), `120` `upcoming`, `1` `date_unverified`, `2` `closed` (plus `4` `archived` historical records = `151` total).
  - **Date Verification Levels (Active `147`):** `145` `date_unverified` (including all `24` listed `open` and `120` listed `upcoming` records — listed cycle dates are **not yet independently verified** and must be confirmed on official provider portals), `2` `closed`, `0` `officially_verified`. Active `open`/`upcoming` records remain discoverable and eligible, while deadlines/assistant views clearly mark unverified dates and never display synthetic confirmed countdowns.
  - **Cross-Border Citizenship Eligibility vs. Manual Country Verification:** **89** active programmes have confirmed cross-border citizenship eligibility (`76` open globally with `citizenship_scope='all'` plus `13` with explicit multi-country `eligible_citizenships` lists), while **38** active programmes require manual country-list verification (`citizenship_scope='specific'` with empty `eligible_citizenships: []` because participating countries vary by embassy/commission or annual call), and **20** active programmes are single-country schemes (`15` India-only and `5` national outbound programmes).
  - **Source Links vs. Recorded Review Metadata:** All **147** active records (`160` total source objects across `151` records) include an official `https://` source URL; **2** active records have recorded source/date review metadata (`ISO YYYY-MM-DD` check date, non-placeholder verification level, and substantive review notes—not an independent audit). See `GLOBAL_CATALOGUE_CORRECTION_REPORT.md`.
- **India-First with Globally Extensible Architecture:** The database schema, country/currency/timezone taxonomy (197 ISO countries), and deterministic rule engine support international citizenships, residences, study destinations, 4.0 GPA, and non-INR currencies whenever verified international records are added via Admin or catalogue import.
- **Eligibility vs. Application Availability:** Deterministic matching rules determine eligibility (`likely_match`, `potential_match`, `more_information_required`, `not_eligible`), while application availability (`open`, `upcoming`, `date_unverified`, `closed`) is tracked and displayed separately. Closed and date-unverified schemes are never counted or presented as open application opportunities.
- **External Submissions & In-App Reminders:** ScholarGo never submits applications on a student's behalf and never collects uploaded identity or financial documents. External applications are submitted directly on official provider portals, and reminders are surfaced in-app only (no email, SMS, or push notifications).

---

## Core Capabilities

- **Scholarship Discovery & Deterministic Eligibility Engine (`frontend/pages/discover.html`, `backend/matching.py`)**
  - Evaluates structured eligibility rules without guessing missing facts or converting across percentage (`0–100%`), board percentile, 10-point CGPA, 4.0 GPA, GATE score (`0–1000`), or currencies.
  - Adapts automatically for non-Indian profiles by hiding India-only criteria (`Class 12 percentage`, Indian state, course, INR income, CGPA, GATE) unless requested.
- **Verified Sources, Verification History & Community Reporting (`backend/import_catalogue.py`)**
  - Idempotent catalogue validation and upserts preserving database primary IDs and user foreign keys (`saved_scholarships`, `application_tracker`, `user_reminders`).
  - Admin verification workflow requires an HTTPS `official_source_url`, ISO `last_verified` date, and documented `verification_notes` before marking a scheme `open` or `upcoming`, plus JSON/CSV status export (`/api/admin/catalogue-report`).
- **Side-by-Side Comparison (`frontend/pages/compare.html`)**
  - Compare 1 to 4 scholarships across eligibility dimensions, original currency awards, grading scales, deadlines/timezones, official sources, and document readiness.
- **Document Readiness & Self-Reported Application Tracker (`frontend/pages/tracker.html`, `backend/document_readiness.py`)**
  - Organizes `required`, `optional`, and `check_with_provider` preparation items and checklists without accepting sensitive file uploads.
- **Timezone-Aware Deadlines & In-App Reminders (`frontend/pages/deadlines.html`)**
  - Uses Python `zoneinfo` and `tzdata`. Converts cutoff times only when the official source publishes an exact cutoff time, and never displays synthetic countdowns for `date_unverified` entries.
- **Grounded AI Assistant & Explicit Privacy Controls (`frontend/pages/assistant.html`)**
  - Uses Gemini (`GEMINI_API_KEY`) for structured message extraction when configured, or deterministic local parsing when unconfigured, while deterministic rules remain the sole authority for eligibility.
  - Both account storage and guest browser memory (up to 30 days of inactivity) are strictly opt-in and can be cleared at any time.
- **Authentication, Optional Google OAuth 2.0/OIDC & Account Deletion (`frontend/pages/account.html`, `backend/oauth_google.py`)**
  - Email/password sessions alongside optional Google Sign-In (requiring password confirmation before linking to an existing password account).
  - Authenticated, CSRF-protected account deletion (`DELETE /api/account`) permanently removes user-owned records and revokes sessions.

---

## Quick Start (Windows PowerShell)

> **Note:** Copy only the commands below—do not copy the PowerShell prompt prefix such as `(venv) PS C:\...>` into your terminal.

### 1. Create and Activate a Virtual Environment

```powershell
cd C:\Users\User\Desktop\ScholarGO
python -m venv venv
.\venv\Scripts\Activate.ps1
```

If PowerShell blocks script activation, run this process-scoped policy command first:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
```

Install pinned dependencies:

```powershell
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
```

### 2. Configure Environment Variables

Copy `backend\.env.example` to `backend\.env` and set your own local values (never commit `backend\.env`):

```powershell
Copy-Item backend\.env.example backend\.env
```

### 3. Backup, Initialize Database & Import Canonical Catalogue

Before running migrations or imports against an existing live database, create a timestamped backup:

```powershell
$ts = Get-Date -Format "yyyyMMdd_HHmmss"
if (Test-Path database\scholargo.db) { Copy-Item database\scholargo.db "database\scholargo_backup_$ts.db" }
python backend\update_database.py
python backend\import_catalogue.py --dry-run
python backend\import_catalogue.py
```

To restore a backup if rollback is needed:

```powershell
Copy-Item "database\scholargo_backup_YYYYMMDD_HHMMSS.db" database\scholargo.db -Force
```

Optional: Create or promote a local administrator account (never uses hardcoded credentials):

```powershell
python backend\create_admin.py --email admin@example.com --name "Catalogue Admin"
```

### 4. Run the Automated Test Suite

All tests run against isolated temporary SQLite databases and do not modify `database\scholargo.db`:

```powershell
python -m unittest discover -s tests -v
```

### 5. Run Backend & Frontend Locally

Open two Windows PowerShell terminals:

Terminal 1 (Flask Backend API on port `5000`):

```powershell
.\venv\Scripts\Activate.ps1
python backend\app.py
```

Terminal 2 (Frontend Static Server on port `8000` with `Cache-Control: no-store`):

```powershell
.\venv\Scripts\Activate.ps1
python backend\serve_frontend.py 8000
```

Then open **http://localhost:8000** in your browser.

---

## Deployment Constraints & Production Checklist

- **Single-Worker Rate Limiting & SQLite Concurrency:** ScholarGo's built-in `RateLimiter` is process-local in-memory, and SQLite is suited for single-worker deployments. Run a single WSGI worker process (e.g., `waitress-serve --listen=127.0.0.1:5000 --threads=4 --chdir=backend app:app` on Windows, or `gunicorn --workers 1 --threads 4 --bind 0.0.0.0:$PORT --chdir backend app:app` on Linux) behind an HTTPS reverse proxy, or migrate to PostgreSQL + Redis rate limiting for multi-worker scaling.
- **Single-Origin External Reviewer Deployment:** Set `SCHOLARGO_SERVE_FRONTEND=1` so Flask serves both the static frontend and `/api/*` from the same HTTPS origin (required for `SameSite=Lax` cookies and strict `Sec-Fetch-Site` CSRF checks). Seed a clean isolated database via `python backend\seed_reviewer_demo.py` (never deploy `database/scholargo.db` or `database/backups/`). See [REVIEWER_DEPLOYMENT.md](REVIEWER_DEPLOYMENT.md) and `render.yaml`.
- **Health & Readiness Probes:** `/api/health` (liveness) and `/api/ready` (database connectivity check without exposing paths or SQL).


---

## Additional Security, Migration & Retention Configuration

| Variable | Description |
| --- | --- |
| `SCHOLARGO_GEMINI_TIMEOUT_SECONDS` | Wall-clock timeout in seconds for Gemini API extraction/explanation requests (default `10.0`). On timeout or SDK error, ScholarGo falls back deterministically to the local parser/summary. |
| `SCHOLARGO_ANON_CLEANUP_INTERVAL_SECONDS` | Interval in seconds for automatic startup, background-thread, and request-throttled purging of expired 30-day guest assistant memory (default `3600`). |
| `SCHOLARGO_REGISTER_IP_LIMIT` / `SCHOLARGO_REGISTER_GLOBAL_LIMIT` | Registration rate limits per IP (default `5`) and globally (default `30`) per `SCHOLARGO_REGISTER_WINDOW_SECONDS` (`600`), plus per-email throttling (`3` per window) and honeypot checks. |
| `SCHOLARGO_LOGIN_ACCOUNT_MAX_FAILURES` / `SCHOLARGO_LOGIN_ACCOUNT_LOCKOUT_SECONDS` | Account-level failed login threshold (default `10` within `900s`) and progressive lockout base duration (`300s`, capped at `900s`) keyed by account email so rotating IP addresses cannot bypass lockouts. |

### Automatic Pre-Migration Backups & Atomic Staging

- Calling `python backend\update_database.py` (or starting `backend\app.py`) automatically creates a timestamped SQLite backup under `database\backups\<name>_pre_migrate_<timestamp>.db` before modifying an existing database.
- All schema and backfill steps run inside a staged temporary database copy and verify `PRAGMA integrity_check` and `PRAGMA foreign_key_check` before atomically replacing the live database file.
