import base64
import hashlib
import json
import logging
import os
import re
import runpy
import shutil
import sqlite3
import sys
import tempfile
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import azure.functions as func
from cryptography.fernet import Fernet, InvalidToken

API_DIR = Path(__file__).resolve().parent
BACKEND_DIR = API_DIR / "backend"
RUNTIME_CONFIG_PATH = API_DIR / "runtime_config.json"
SEED_DB_PATH = API_DIR / "database" / "scholargo_seed.db"
DEFAULT_RUNTIME_DB = "/tmp/scholargo.db"
DEFAULT_SITE_ORIGIN = "https://ashy-rock-0e2c7060f.8.azurestaticapps.net"

SESSION_HEADER_NAME = "X-ScholarGo-Session"
SESSION_CLEAR_HEADER_NAME = "X-ScholarGo-Session-Clear"
SESSION_SNAPSHOT_SEP = "~"
SESSION_SNAPSHOT_TTL_SECONDS = 60 * 60 * 24 * 7
OAUTH_STATE_PREFIX = "sg1."
OAUTH_STATE_TTL_SECONDS = 600
_OAUTH_START_RE = re.compile(r"^/api/auth/(google|github|discord)/start$")
_OAUTH_CALLBACK_RE = re.compile(r"^/api/auth/(google|github|discord)/callback$")
_EXPLICIT_LOGOUT_ROUTES = {("POST", "/api/logout"), ("DELETE", "/api/account")}


def _load_bundled_runtime_config() -> None:
    """Load CI-bundled config from GitHub Secrets without overriding Azure App Settings."""
    if not RUNTIME_CONFIG_PATH.exists():
        return
    try:
        data = json.loads(RUNTIME_CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return
        loaded = 0
        for key, value in data.items():
            if not isinstance(key, str) or not isinstance(value, str):
                continue
            cleaned = value.strip()
            if cleaned and not os.environ.get(key):
                os.environ[key] = cleaned
                loaded += 1
        logging.info("Loaded %d runtime config value(s) from runtime_config.json.", loaded)
    except Exception:
        logging.exception("Failed to read bundled runtime_config.json.")


_load_bundled_runtime_config()

for entry in (str(BACKEND_DIR), str(API_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)


def _resolve_writable_db_path() -> str:
    """Use configured absolute writable path, otherwise fall back to /tmp/scholargo.db."""
    configured = (os.environ.get("SCHOLARGO_DATABASE") or "").strip()
    if configured and Path(configured).is_absolute():
        candidate = Path(configured)
        try:
            candidate.parent.mkdir(parents=True, exist_ok=True)
            probe = candidate.parent / ".scholargo_write_probe"
            probe.touch()
            probe.unlink(missing_ok=True)
            return str(candidate)
        except OSError:
            logging.warning(
                "SCHOLARGO_DATABASE=%s is not writable; falling back to %s.",
                configured,
                DEFAULT_RUNTIME_DB,
            )
    elif configured:
        logging.warning(
            "SCHOLARGO_DATABASE=%s is relative (read-only on Azure Functions); using %s.",
            configured,
            DEFAULT_RUNTIME_DB,
        )
    return DEFAULT_RUNTIME_DB


RUNTIME_DB_PATH = _resolve_writable_db_path()
os.environ["SCHOLARGO_DATABASE"] = RUNTIME_DB_PATH
os.environ["SCHOLARGO_SERVE_FRONTEND"] = "0"
os.environ.setdefault("SCHOLARGO_TRUST_PROXY", "1")
os.environ.setdefault("SCHOLARGO_TRUST_PROXY_HOPS", "1")
os.environ.setdefault("SCHOLARGO_COOKIE_SECURE", "1")
os.environ.setdefault("SCHOLARGO_ENABLE_CLEANUP_THREAD", "0")
os.environ.setdefault("SCHOLARGO_ALLOWED_ORIGINS", DEFAULT_SITE_ORIGIN)
os.environ.setdefault("SCHOLARGO_FRONTEND_ORIGIN", DEFAULT_SITE_ORIGIN)


def _bootstrap_database_file(target_db_path: str) -> None:
    """Atomically copy pre-seeded SQLite catalogue into /tmp if missing or empty."""
    target = Path(target_db_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists() and target.stat().st_size > 0:
        return

    if SEED_DB_PATH.exists() and SEED_DB_PATH.stat().st_size > 0:
        fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".scholargo_init_")
        os.close(fd)
        try:
            shutil.copy2(SEED_DB_PATH, tmp_name)
            os.replace(tmp_name, target)
            logging.info("Copied pre-seeded database to %s.", target)
        except Exception:
            Path(tmp_name).unlink(missing_ok=True)
            raise


_bootstrap_database_file(RUNTIME_DB_PATH)

from app import app as flask_app  # noqa: E402

FRONTEND_ORIGIN = os.environ.get("SCHOLARGO_FRONTEND_ORIGIN", DEFAULT_SITE_ORIGIN).rstrip("/")
_cookie_host = urlsplit(FRONTEND_ORIGIN).hostname
if _cookie_host and _cookie_host not in ("localhost", "127.0.0.1"):
    flask_app.config["SESSION_COOKIE_DOMAIN"] = _cookie_host
    flask_app.config["SESSION_COOKIE_PATH"] = "/"


def _seed_if_empty() -> None:
    """Fallback seeder when no pre-seeded DB bundle is present."""
    from db import get_db_connection

    conn = get_db_connection()
    try:
        sch_count = conn.execute("SELECT COUNT(*) FROM scholarships").fetchone()[0]
        portal_count = conn.execute("SELECT COUNT(*) FROM discovery_portals").fetchone()[0]
    finally:
        conn.close()

    if sch_count == 0:
        from import_catalogue import DEFAULT_CATALOGUE_PATH, import_catalogue

        report = import_catalogue(
            catalogue_path=DEFAULT_CATALOGUE_PATH,
            db_path=RUNTIME_DB_PATH,
            dry_run=False,
            create_backup=False,
        )
        if report.get("rejected"):
            raise RuntimeError(f"Catalogue import rejected records: {report['rejected']}")
        logging.info("Seeded scholarship catalogue into %s.", RUNTIME_DB_PATH)

    if portal_count == 0:
        seed_script = BACKEND_DIR / "seed.py"
        if seed_script.exists():
            runpy.run_path(str(seed_script), run_name="__main__")
            logging.info("Seeded discovery portals into %s.", RUNTIME_DB_PATH)


try:
    _seed_if_empty()
except Exception:
    logging.exception("ScholarGO automatic database seeding failed.")


def _state_cipher() -> Fernet:
    raw_key = str(flask_app.secret_key or "").encode("utf-8")
    digest = hashlib.sha256(b"scholargo-azure-oauth-state|" + raw_key).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _mark_oauth_state_used(token: str) -> bool:
    """Atomically record OAuth state hash in SQLite; return False if already consumed."""
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = int(time.time())
    try:
        conn = sqlite3.connect(RUNTIME_DB_PATH, timeout=10.0)
        try:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS _azure_used_oauth_states ("
                "state_hash TEXT PRIMARY KEY, expires_at INTEGER NOT NULL)"
            )
            conn.execute("DELETE FROM _azure_used_oauth_states WHERE expires_at < ?", (now,))
            cur = conn.execute(
                "INSERT OR IGNORE INTO _azure_used_oauth_states (state_hash, expires_at) VALUES (?, ?)",
                (token_hash, now + OAUTH_STATE_TTL_SECONDS + 60),
            )
            conn.commit()
            return cur.rowcount == 1
        finally:
            conn.close()
    except Exception:
        logging.exception("OAuth replay-check table unavailable.")
        return True


def _build_user_snapshot(cipher: Fernet, user_id: int) -> str:
    """Encrypt non-sensitive user profile + OAuth identity links for cross-worker hydration.

    Password hashes are never included. Encrypted with a Fernet key derived from
    SCHOLARGO_SECRET_KEY so clients cannot read, forge, or tamper with it.
    """
    try:
        conn = sqlite3.connect(RUNTIME_DB_PATH, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT id, full_name, email, role, preferred_language, timezone "
                "FROM users WHERE id = ?",
                (int(user_id),),
            ).fetchone()
            if not row:
                return ""
            identities = [
                [
                    str(r["provider"]),
                    str(r["provider_subject"]),
                    str(r["email_at_link"] or ""),
                    1 if int(r["email_verified"] or 0) else 0,
                ]
                for r in conn.execute(
                    "SELECT provider, provider_subject, email_at_link, email_verified "
                    "FROM user_oauth_identities WHERE user_id = ? ORDER BY provider",
                    (int(user_id),),
                ).fetchall()
            ]
        finally:
            conn.close()
        payload = {
            "id": int(row["id"]),
            "fn": str(row["full_name"] or ""),
            "em": str(row["email"] or ""),
            "rl": "admin" if row["role"] == "admin" else "student",
            "lg": "hi" if row["preferred_language"] == "hi" else "en",
            "tz": str(row["timezone"] or "Asia/Kolkata"),
            "oi": identities,
        }
        return cipher.encrypt(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    except Exception:
        logging.exception("Failed to build cross-worker user snapshot.")
        return ""


def _hydrate_user_from_snapshot(cipher: Fernet, snapshot_tok: str, expected_uid: int) -> int | None:
    """Ensure the authenticated user exists in this worker's /tmp SQLite DB.

    Returns the local SQLite users.id on this worker (which may differ from
    expected_uid if another worker assigned a different AUTOINCREMENT id).
    """
    try:
        raw = cipher.decrypt(snapshot_tok.encode("ascii"), ttl=SESSION_SNAPSHOT_TTL_SECONDS)
        snap = json.loads(raw.decode("utf-8"))
        if not isinstance(snap, dict):
            return None
        snap_uid = int(snap.get("id"))
        if snap_uid != int(expected_uid):
            return None
        email = str(snap.get("em") or "").strip()
        full_name = str(snap.get("fn") or "").strip() or "ScholarGo Student"
        role = "admin" if snap.get("rl") == "admin" else "student"
        pref_lang = "hi" if snap.get("lg") == "hi" else "en"
        tz = str(snap.get("tz") or "Asia/Kolkata").strip() or "Asia/Kolkata"
        raw_identities = snap.get("oi") if isinstance(snap.get("oi"), list) else []
        if not email:
            return None
    except (InvalidToken, ValueError, TypeError, json.JSONDecodeError):
        return None

    try:
        conn = sqlite3.connect(RUNTIME_DB_PATH, timeout=10.0)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            local_uid: int | None = None

            # 1. Match existing user by linked OAuth identity first.
            for item in raw_identities:
                if not isinstance(item, list) or len(item) < 2:
                    continue
                prov, subj = str(item[0]), str(item[1])
                if not prov or not subj:
                    continue
                found = conn.execute(
                    "SELECT user_id FROM user_oauth_identities WHERE provider = ? AND provider_subject = ?",
                    (prov, subj),
                ).fetchone()
                if found:
                    local_uid = int(found[0])
                    break

            # 2. Match existing user by case-insensitive email.
            if local_uid is None:
                found_email = conn.execute(
                    "SELECT id FROM users WHERE LOWER(email) = LOWER(?)",
                    (email,),
                ).fetchone()
                if found_email:
                    local_uid = int(found_email[0])

            # 3. Insert user row on this worker (preserve id if free, otherwise autoincrement).
            if local_uid is None:
                id_taken = conn.execute(
                    "SELECT id FROM users WHERE id = ?",
                    (snap_uid,),
                ).fetchone()
                if not id_taken:
                    conn.execute(
                        "INSERT OR IGNORE INTO users "
                        "(id, full_name, email, password_hash, role, preferred_language, timezone) "
                        "VALUES (?, ?, ?, '!hydrated-cross-worker', ?, ?, ?)",
                        (snap_uid, full_name, email, role, pref_lang, tz),
                    )
                    recheck = conn.execute(
                        "SELECT id FROM users WHERE LOWER(email) = LOWER(?)",
                        (email,),
                    ).fetchone()
                    local_uid = int(recheck[0]) if recheck else snap_uid
                else:
                    cur = conn.execute(
                        "INSERT INTO users "
                        "(full_name, email, password_hash, role, preferred_language, timezone) "
                        "VALUES (?, ?, '!hydrated-cross-worker', ?, ?, ?)",
                        (full_name, email, role, pref_lang, tz),
                    )
                    local_uid = int(cur.lastrowid)

            # 4. Ensure linked OAuth identities exist for this local user_id.
            for item in raw_identities:
                if not isinstance(item, list) or len(item) < 2:
                    continue
                prov = str(item[0]).strip()
                subj = str(item[1]).strip()
                email_at_link = str(item[2]) if len(item) > 2 else email
                email_verified = 1 if (len(item) > 3 and int(item[3] or 0)) else 0
                if prov and subj:
                    conn.execute(
                        "INSERT OR IGNORE INTO user_oauth_identities "
                        "(user_id, provider, provider_subject, email_at_link, email_verified) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (local_uid, prov, subj, email_at_link, email_verified),
                    )

            conn.commit()
            return local_uid
        finally:
            conn.close()
    except Exception:
        logging.exception("Failed to hydrate user snapshot on worker instance.")
        return None


def _extract_session_cookie_value(set_cookie_values: list[str], cookie_name: str) -> tuple[bool, str]:
    """Return (found, value) for cookie_name from outgoing Set-Cookie header strings."""
    found = False
    value = ""
    for raw in set_cookie_values:
        parsed = SimpleCookie()
        try:
            parsed.load(raw)
        except Exception:
            continue
        if cookie_name in parsed:
            found = True
            value = parsed[cookie_name].value
    return found, value


def _inject_session_cookie(environ: dict, cookie_name: str, session_val: str) -> None:
    existing = (environ.get("HTTP_COOKIE") or "").strip()
    parts = [p.strip() for p in existing.split(";") if p.strip() and not p.strip().startswith(f"{cookie_name}=")]
    parts.append(f"{cookie_name}={session_val}")
    environ["HTTP_COOKIE"] = "; ".join(parts)


def _rewrite_query_param(url_or_qs: str, param_name: str, new_value: str, is_full_url: bool) -> str:
    if is_full_url:
        split = urlsplit(url_or_qs)
        params = [(k, new_value if k == param_name else v) for k, v in parse_qsl(split.query, keep_blank_values=True)]
        return urlunsplit((split.scheme, split.netloc, split.path, urlencode(params), split.fragment))
    params = [(k, new_value if k == param_name else v) for k, v in parse_qsl(url_or_qs, keep_blank_values=True)]
    return urlencode(params)


class _AzureSessionBridgeMiddleware:
    """Bridges Flask signed sessions across Azure SWA when Set-Cookie is stripped.

    - Mirrors Flask's signed session cookie via X-ScholarGo-Session header (same
      HMAC-signed payload validated by Flask's own session serializer and CSRF).
    - Attaches a Fernet-encrypted non-sensitive user snapshot (~<token>) so users
      stay signed in seamlessly even when Azure routes requests across multiple
      ephemeral /tmp SQLite worker instances.
    - Seals OAuth pending state (state, nonce, PKCE verifier) in a Fernet-encrypted
      state parameter so Google/GitHub/Discord logins succeed without Set-Cookie.
    - Passes the newly signed session back via URL fragment (#sg_session=...) on
      OAuth completion redirects to the frontend (never sent to servers/logs).
    """

    def __init__(self, wsgi_app):
        self._app = wsgi_app
        self._cookie_name = flask_app.config.get("SESSION_COOKIE_NAME", "session")
        self._serializer = flask_app.session_interface.get_signing_serializer(flask_app)
        self._cipher = _state_cipher()

    def _has_cookie(self, environ: dict) -> bool:
        raw = environ.get("HTTP_COOKIE") or ""
        return any(p.strip().startswith(f"{self._cookie_name}=") for p in raw.split(";"))

    def _seal_session_value(self, session_val: str) -> str:
        """Append Fernet-encrypted user snapshot when session holds an authenticated user_id."""
        if not session_val or SESSION_SNAPSHOT_SEP in session_val:
            return session_val
        try:
            sess_data = self._serializer.loads(session_val)
            if isinstance(sess_data, dict) and sess_data.get("user_id") is not None:
                snap = _build_user_snapshot(self._cipher, int(sess_data["user_id"]))
                if snap:
                    return f"{session_val}{SESSION_SNAPSHOT_SEP}{snap}"
        except Exception:
            pass
        return session_val

    def _handle_oauth_callback_inbound(self, environ: dict, provider: str) -> None:
        qs = environ.get("QUERY_STRING") or ""
        params = dict(parse_qsl(qs, keep_blank_values=True))
        state_val = params.get("state") or ""
        if not state_val.startswith(OAUTH_STATE_PREFIX):
            return
        token = state_val[len(OAUTH_STATE_PREFIX):]
        try:
            decrypted = json.loads(
                self._cipher.decrypt(token.encode("ascii"), ttl=OAUTH_STATE_TTL_SECONDS).decode("utf-8")
            )
            if not isinstance(decrypted, dict) or decrypted.get("p") != provider:
                return
            if not _mark_oauth_state_used(token):
                logging.warning("Rejected replayed OAuth state token for %s.", provider)
                return
            orig_state = str(decrypted["s"])
            restored_session = {
                f"oauth_{provider}": {
                    "state": orig_state,
                    "nonce": decrypted.get("n", ""),
                    "code_verifier": decrypted.get("v", ""),
                    "expires_at": float(time.time() + 120),
                    "next": decrypted.get("x", "/pages/account.html"),
                    "origin": decrypted.get("o", "/pages/login.html"),
                    "mode": decrypted.get("m", "auth"),
                }
            }
            if decrypted.get("u"):
                restored_session["user_id"] = decrypted["u"]
            signed_cookie = self._serializer.dumps(restored_session)
            _inject_session_cookie(environ, self._cookie_name, signed_cookie)
            environ["QUERY_STRING"] = _rewrite_query_param(qs, "state", orig_state, is_full_url=False)
        except InvalidToken:
            logging.warning("Invalid or expired encrypted OAuth state for %s.", provider)
        except Exception:
            logging.exception("Failed to restore encrypted OAuth state for %s.", provider)

    def __call__(self, environ: dict, start_response):
        path = environ.get("PATH_INFO") or ""
        method = (environ.get("REQUEST_METHOD") or "GET").upper()
        is_explicit_logout = (method, path) in _EXPLICIT_LOGOUT_ROUTES

        # Inbound: restore Flask session cookie (and hydrate user on cold worker) from X-ScholarGo-Session.
        raw_header_session = (environ.get("HTTP_X_SCHOLARGO_SESSION") or "").strip()
        inbound_cookie = ""
        inbound_had_snapshot = False
        remapped_session_cookie = ""

        if raw_header_session and not self._has_cookie(environ):
            if SESSION_SNAPSHOT_SEP in raw_header_session:
                inbound_cookie, snapshot_tok = raw_header_session.split(SESSION_SNAPSHOT_SEP, 1)
                inbound_cookie = inbound_cookie.strip()
                snapshot_tok = snapshot_tok.strip()
                inbound_had_snapshot = bool(snapshot_tok)
            else:
                inbound_cookie = raw_header_session
                snapshot_tok = ""

            if inbound_cookie and snapshot_tok:
                try:
                    sess_data = self._serializer.loads(inbound_cookie)
                    if isinstance(sess_data, dict) and sess_data.get("user_id") is not None:
                        expected_uid = int(sess_data["user_id"])
                        local_uid = _hydrate_user_from_snapshot(self._cipher, snapshot_tok, expected_uid)
                        if local_uid is not None and local_uid != expected_uid:
                            sess_data["user_id"] = local_uid
                            remapped_session_cookie = self._serializer.dumps(sess_data)
                            inbound_cookie = remapped_session_cookie
                except Exception:
                    pass

            if inbound_cookie:
                _inject_session_cookie(environ, self._cookie_name, inbound_cookie)

        # Inbound: restore OAuth state/nonce/PKCE verifier from encrypted state param.
        cb_match = _OAUTH_CALLBACK_RE.match(path)
        if cb_match:
            self._handle_oauth_callback_inbound(environ, cb_match.group(1))

        captured: dict = {"status": "200 OK", "headers": []}

        def _capturing_start_response(status, response_headers, exc_info=None):
            captured["status"] = status
            captured["headers"] = list(response_headers)
            if exc_info:
                return start_response(status, response_headers, exc_info)
            return lambda _data: None

        chunks = list(self._app(environ, _capturing_start_response))
        status_str = captured["status"]
        headers = captured["headers"]
        status_code = int(status_str.split(" ", 1)[0]) if status_str else 200

        set_cookies = [v for k, v in headers if k.lower() == "set-cookie"]
        found_cookie, session_val = _extract_session_cookie_value(set_cookies, self._cookie_name)
        sealed_outbound = ""

        if found_cookie:
            if session_val:
                sealed_outbound = self._seal_session_value(session_val)
                headers.append((SESSION_HEADER_NAME, sealed_outbound))
            elif is_explicit_logout and 200 <= status_code < 300:
                headers.append((SESSION_CLEAR_HEADER_NAME, "1"))
        elif is_explicit_logout and 200 <= status_code < 300:
            headers.append((SESSION_CLEAR_HEADER_NAME, "1"))
        elif remapped_session_cookie and 200 <= status_code < 300:
            sealed_outbound = self._seal_session_value(remapped_session_cookie)
            headers.append((SESSION_HEADER_NAME, sealed_outbound))
        elif inbound_cookie and not inbound_had_snapshot and 200 <= status_code < 300:
            # Silently upgrade pre-fix browser sessions once they touch a worker that has the user row.
            upgraded = self._seal_session_value(inbound_cookie)
            if SESSION_SNAPSHOT_SEP in upgraded:
                headers.append((SESSION_HEADER_NAME, upgraded))

        # Outbound on OAuth start: seal Flask's oauth_<provider> session into encrypted state param.
        start_match = _OAUTH_START_RE.match(path)
        if start_match and status_code in (301, 302, 303, 307, 308) and found_cookie and session_val:
            provider = start_match.group(1)
            try:
                sess_data = self._serializer.loads(session_val)
                oauth_data = sess_data.get(f"oauth_{provider}") if isinstance(sess_data, dict) else None
                if isinstance(oauth_data, dict) and oauth_data.get("state"):
                    compact = {
                        "p": provider,
                        "s": oauth_data["state"],
                        "n": oauth_data.get("nonce", ""),
                        "v": oauth_data.get("code_verifier", ""),
                        "x": oauth_data.get("next", "/pages/account.html"),
                        "o": oauth_data.get("origin", "/pages/login.html"),
                        "m": oauth_data.get("mode", "auth"),
                    }
                    if isinstance(sess_data, dict) and sess_data.get("user_id"):
                        compact["u"] = sess_data["user_id"]
                    sealed = OAUTH_STATE_PREFIX + self._cipher.encrypt(
                        json.dumps(compact, separators=(",", ":")).encode("utf-8")
                    ).decode("ascii")
                    headers = [
                        (k, _rewrite_query_param(v, "state", sealed, is_full_url=True) if k.lower() == "location" else v)
                        for k, v in headers
                    ]
            except Exception:
                logging.exception("Failed to encrypt outbound OAuth state for %s.", provider)

        # Outbound on OAuth callback redirect back to our frontend: deliver sealed session via URL fragment.
        if cb_match and status_code in (301, 302, 303, 307, 308) and found_cookie and session_val:
            frag_session = sealed_outbound or self._seal_session_value(session_val)
            new_headers = []
            for k, v in headers:
                if k.lower() == "location" and v.startswith(FRONTEND_ORIGIN):
                    base_loc = v.split("#", 1)[0]
                    v = f"{base_loc}#sg_session={frag_session}"
                new_headers.append((k, v))
            headers = new_headers

        headers.append(("X-ScholarGo-Cookie-Count", str(len(set_cookies))))
        start_response(status_str, headers)
        return chunks


_bridged_wsgi_app = _AzureSessionBridgeMiddleware(flask_app.wsgi_app)
app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


@app.route(
    route="{*route}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
def flask_proxy(
    req: func.HttpRequest,
    context: func.Context,
) -> func.HttpResponse:
    return func.WsgiMiddleware(_bridged_wsgi_app).handle(req, context)
