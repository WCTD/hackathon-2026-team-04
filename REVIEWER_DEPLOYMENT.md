# ScholarGo — External Reviewer Staging Deployment Guide

## Architecture: Single-Origin HTTPS + Single-Worker WSGI + Persistent SQLite Disk

ScholarGo configures `SESSION_COOKIE_SAMESITE="Lax"` (`backend/app.py`) and rejects `Sec-Fetch-Site: cross-site` on state-changing API calls (`backend/security.py`). **Do not host the frontend and backend on separate domains**, as cross-site cookies and CSRF validation will break login, saved items, tracker updates, and assistant consent.

Instead, enable `SCHOLARGO_SERVE_FRONTEND=1` so the Flask WSGI service serves both the static `frontend/` pages and `/api/*` from the same HTTPS origin.

### Recommended Host Options
- **Render Web Service + Persistent Disk** (blueprint included in `render.yaml`, mounted at `/var/data`).
- **Railway or Fly.io** with a Persistent Volume mounted at `/var/data` and `numInstances: 1`.
- **Avoid ephemeral serverless/free-tier stateless containers** (e.g., Vercel/Netlify Functions or ephemeral dynos without a persistent disk), because SQLite writes and session-bound guest memory will be lost on restart.

---

## Start Commands (Single Worker Required for SQLite + In-Memory Rate Limiters)

- **Linux (Render / Fly / Railway):**
  ```bash
  gunicorn --workers 1 --threads 4 --bind 0.0.0.0:$PORT --chdir backend app:app
  ```
- **Windows (Local / VM):**
  ```powershell
  waitress-serve --listen=127.0.0.1:5000 --threads=4 --chdir=backend app:app
  ```

---

## Required Environment Variables

Set these in the hosting dashboard (never commit real secrets or `.env`):

| Variable | Value / Notes |
| --- | --- |
| `SCHOLARGO_ENV` | `production` |
| `SCHOLARGO_SERVE_FRONTEND` | `1` |
| `SCHOLARGO_COOKIE_SECURE` | `1` |
| `SCHOLARGO_TRUST_PROXY` | `1` (behind TLS reverse proxy) |
| `SCHOLARGO_TRUST_PROXY_HOPS` | `1` |
| `SCHOLARGO_DATABASE` | `/var/data/scholargo_demo.db` |
| `SCHOLARGO_SECRET_KEY` | Freshly generated 64-char random hex secret |
| `SCHOLARGO_ALLOWED_ORIGINS` | `https://<staging-domain>` |
| `SCHOLARGO_FRONTEND_ORIGIN` | `https://<staging-domain>` |
| `GEMINI_API_KEY` | Optional server-side Gemini API key (leave unset for deterministic local fallback) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` |

---

## Exact Google OAuth 2.0 / OIDC Staging Configuration

Verified against `backend/app.py` and `backend/oauth_google.py`:

- **Authorized JavaScript Origin:** `https://<staging-domain>`
- **Authorized Redirect URI (`GOOGLE_REDIRECT_URI`):** `https://<staging-domain>/api/auth/google/callback`
- **OAuth Start Route:** `GET /api/auth/google/start`
- **Existing-Account Link Route:** `POST /api/auth/google/link`
- **Secrets:** Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in server environment variables only.

---

## Seed the Isolated Reviewer Demo Database

**Never deploy `database/scholargo.db` or `database/backups/`.** After attaching the persistent disk, run once (idempotent on re-runs):

```bash
SCHOLARGO_DATABASE=/var/data/scholargo_demo.db python backend/seed_reviewer_demo.py
```

- Creates `reviewer.student@scholargo-demo.invalid` with a synthetic undergraduate profile, 1 saved scholarship, 1 tracked application + checklist, and 1 verified-exam reminder (`gate-2027`).
- Pass `--student-password <10+-char-password>` (or `SCHOLARGO_DEMO_STUDENT_PASSWORD`) to choose a password, or omit it to generate a secure random one printed once to stdout.
- Optionally pass `--admin-password <10+-char-password>` (or `SCHOLARGO_DEMO_ADMIN_PASSWORD`) to also seed `reviewer.admin@scholargo-demo.invalid`.
