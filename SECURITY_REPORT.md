# ScholarGo — Final Security Hardening Report

## 1. Executive Summary

A focused security-hardening pass was completed on ScholarGo following the global catalogue correction pass. All existing features, user accounts, database tables, and the **151-record** global scholarship catalogue (`147` active, `4` archived) were preserved intact without resetting or altering the live database.

---

## 2. Phase 0 Audit & Confirmed Issues Fixed

| # | Area | Finding | Status |
| --- | --- | --- | --- |
| 1 | Rate Limiting & Login Guard Memory Bounds | `RateLimiter._hits` and `AccountLoginGuard._records` lacked expiration pruning and dictionary size caps. | **Fixed** (`backend/security.py`) |
| 2 | Account Lockout Anti-DoS & Timing | `AccountLoginGuard` escalated lockouts up to 3,600s without quiet-window cooldown reset, and `login()` recorded guard state for non-existent emails. | **Fixed** (`backend/security.py`, `backend/app.py`) |
| 3 | Gemini Worker Pool & Timeouts | `_generate_gemini_content_with_timeout()` created a new `ThreadPoolExecutor` per request; hung calls could accumulate threads. | **Fixed** (`backend/app.py` — bounded shared `_GEMINI_EXECUTOR` + `BoundedSemaphore`) |
| 4 | Production Secret & Startup Validation | Production startup checked only placeholder/non-empty `SCHOLARGO_SECRET_KEY`, without enforcing length/entropy, rejecting `SCHOLARGO_DEBUG=1`, or blocking wildcard CORS `*`. | **Fixed** (`backend/security.py`, `backend/app.py`) |
| 5 | Guest Memory Session Isolation | Fresh guest sessions could pass an arbitrary `anonymous_id` to `/api/assistant/guest-consent`. | **Fixed** (`backend/app.py`) |
| 6 | Discovery Rate Limit & Admin Account Deletion Cleanup | `GET /api/scholarships` lacked rate limiting, and `DELETE /api/account` did not clear `scholarships.last_reviewed_by`. | **Fixed** (`backend/app.py`) |
| 7 | Browser Content-Security-Policy (CSP) | Non-API CSP lacked `style-src 'self' 'unsafe-inline'` and explicit `script-src 'self'`. | **Fixed** (`backend/security.py`) |

---

## 3. Existing Security Controls Verified Intact

- **Password Hashing:** `werkzeug.security.generate_password_hash` / `check_password_hash` (scrypt/PBKDF2); passwords are never logged, stored in sessions, or returned by any API endpoint.
- **Session & Cookie Security:** `HttpOnly=True`, `SameSite="Lax"`, `Secure=True` in production (`SCHOLARGO_ENV=production` or `SCHOLARGO_COOKIE_SECURE=1`), `session.clear()` on login, registration, OAuth login, logout, and account deletion.
- **CSRF Protection:** `validate_browser_csrf()` enforces `Sec-Fetch-Site`, `Origin`/`Referer` allowlisting, and constant-time `X-CSRF-Token` verification across all state-changing `/api/*` routes (`POST`, `PUT`, `PATCH`, `DELETE`).
- **Google OAuth 2.0 / OIDC:** Server-side `state` + `nonce` validation, audience/issuer verification via `google-auth`, safe relative redirect validation, and explicit password confirmation before linking an existing email/password account (`POST /api/auth/google/link`).
- **SQL Injection & Input Validation:** Parameterized `?` SQL bindings across `app.py`, `repository.py`, `import_catalogue.py`, and `update_database.py`; strict allowlists for dynamic columns, sorting, and filtering; `MAX_CONTENT_LENGTH = 1 MB`; rejection of `NaN`/`Infinity` and boolean IDs.
- **Privacy, Consent & Retention:** Opt-in account profile and conversation history storage (`revoking consent` immediately clears stored fields/history); opt-in 30-day guest memory with automatic startup, throttled `before_request`, and daemon cleanup; zero student income values in logs or public impact metrics.
- **Database Migration & Backup Safety:** Pre-migration SQLite online backups under `database/backups/`, atomic staged temporary DB migration with `PRAGMA integrity_check` and `PRAGMA foreign_key_check`, and FK-safe table rebuilds (`PRAGMA foreign_keys = OFF` outside `BEGIN IMMEDIATE; ... COMMIT;`).

---

## 4. Non-Applicable / Intentionally Deferred Items & Remaining Risks

- **Single-Process In-Memory Rate Limiters (Documented Limitation):** `RateLimiter` and `AccountLoginGuard` hold state in Python process memory. For a local or single-worker hackathon deployment, run a single WSGI worker process (`python backend\app.py` or `waitress-serve --threads=4`). Multi-worker production deployments should front the app with reverse-proxy rate limiting or a shared Redis store.
- **Self-Service Password Reset Flow (Not Present / Deferred):** ScholarGo does not currently implement an outbound email/SMTP password-reset flow (to avoid inventing email infrastructure or secrets). Adding a password-reset feature is documented as a future enhancement rather than invented in this pass.
- **Dependency Vulnerability Audit Tooling:** `pip-audit` and `safety` are not installed in this environment, so an automated CVE scan was not executed here. `backend/requirements.txt` pins explicit package bounds (`Flask==3.1.3`, `flask-cors==6.0.5`, `Werkzeug==3.1.9`, `python-dotenv==1.2.4`, `google-genai==3.9.0`, `google-auth>=2.56.0,<3.0.0`, `requests==2.32.3`, `cryptography>=44.0.0,<52.0.0`, `tzdata==2024.2`, `waitress==3.0.2`, `gunicorn>=23.0.0,<24.0.0; sys_platform != "win32"`, `pytest==9.2.0`); run `pip-audit -r backend\requirements.txt` in a virtual environment with `pip-audit` installed if desired.

---

## 5. Exact Test Execution Results

- **Python Bytecode Compilation:** `python -m compileall -q backend tests` passed across all **36** `.py` files in `backend/` and `tests/`.
- **Frontend Asset & Runtime Verification:** All **174** local `src`/`href` asset links across **14** HTML pages (`frontend/index.html` + `13` pages in `frontend/pages/`) resolved cleanly, and live Chromium verification against single-origin Flask (`SCHOLARGO_SERVE_FRONTEND=1`) across Home, Discover, Deadlines, Impact, Assistant, Login, and Account (`18` JS files in `frontend/js/`) passed with **0** console/page errors (`node.exe` is not installed on this Windows host, so `node --check` was not run).
- **Full Automated Test Suite:**
  - **Commands:** `python -m pytest -v` and `python -m unittest discover -s tests` (executed in `scholargo_venv` against isolated temporary SQLite databases)
  - **Passed:** **115** tests (`18` test modules; `34` subtests in `pytest`)
  - **Failed:** **0**
  - **Errors:** **0**
  - **Skipped / Not Run:** **0** unit/integration tests skipped; live external Google OAuth and live Gemini network calls were tested via mocked/timeout harnesses because external credentials/network are absent in offline test runs.

---

## 6. Database Preservation Statement

The user's existing database (`database/scholargo.db`) was **never deleted, reset, or modified**. All schema, migration, rollback, and API tests executed strictly against isolated temporary SQLite databases created via `tempfile.TemporaryDirectory()`.
