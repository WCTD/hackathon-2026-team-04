"""Security, Google OAuth 2.0/OIDC, CSRF/Origin, rate-limit, and baseline DB migration tests."""

import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = str(PROJECT_ROOT / "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

_TEMP = tempfile.TemporaryDirectory()
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_security.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-security-secret-key")

import app as scholargo_app
from db import get_db_connection
from import_catalogue import import_catalogue
import oauth_google
from security import is_placeholder_value
from update_database import migrate


class SecurityOAuthAndMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-security-secret-key")

    def setUp(self):
        scholargo_app.rate_limiter.reset()
        migrate()
        conn = get_db_connection()
        try:
            for table in (
                "admin_audit_logs",
                "reviewer_feedback",
                "scholarship_reports",
                "scholarship_verification_history",
                "scholarship_sources",
                "scholarship_destination_eligibility",
                "scholarship_residence_eligibility",
                "scholarship_citizenship_eligibility",
                "user_oauth_identities",
                "user_reminders",
                "account_assistant_history",
                "anonymous_assistant_memory",
                "application_checklist",
                "application_tracker",
                "saved_scholarships",
                "assistant_profiles",
                "users",
                "scholarships",
            ):
                conn.execute(f"DELETE FROM {table}")
            conn.commit()
        finally:
            conn.close()
        self.client = scholargo_app.app.test_client()

    def tearDown(self):
        scholargo_app.rate_limiter.reset()

    def test_placeholder_detection_and_security_headers(self):
        for fake in (
            "",
            "paste_your_actual_gemini_api_key_here",
            "replace_with_your_google_client_id",
            "replace-with-your-own-random-secret-key",
            "changeme",
            "change-me",
        ):
            self.assertTrue(is_placeholder_value(fake), f"Expected placeholder detection for '{fake}'")
        self.assertFalse(is_placeholder_value("real-9f8e7d6c5b4a3210-high-entropy-secret"))

        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(health.headers.get("X-Frame-Options"), "DENY")
        self.assertIn("default-src", health.headers.get("Content-Security-Policy", ""))

    def test_browser_csrf_origin_and_content_type_enforcement(self):
        # Cross-origin mutation rejected with 403
        cross_origin = self.client.post(
            "/api/register",
            headers={"Origin": "https://evil.example.com"},
            json={"full_name": "Evil User", "email": "evil@example.com", "password": "password123"},
        )
        self.assertEqual(cross_origin.status_code, 403)

        # Allowed browser Origin without X-CSRF-Token rejected with 403
        no_csrf = self.client.post(
            "/api/register",
            headers={"Origin": "http://localhost:8000"},
            json={"full_name": "No Token", "email": "nocsrf@example.com", "password": "password123"},
        )
        self.assertEqual(no_csrf.status_code, 403)

        # Fetch CSRF token then mutate with Origin + X-CSRF-Token succeeds
        tok = self.client.get("/api/csrf-token").get_json()["csrf_token"]
        with_csrf = self.client.post(
            "/api/register",
            headers={"Origin": "http://localhost:8000", "X-CSRF-Token": tok},
            json={"full_name": "Valid CSRF", "email": "validcsrf@example.com", "password": "password123"},
        )
        self.assertEqual(with_csrf.status_code, 201)

        # Non-JSON payload rejected with 415
        bad_ct = self.client.post(
            "/api/login",
            data="email=a&password=b",
            content_type="text/plain",
        )
        self.assertEqual(bad_ct.status_code, 415)

    def test_login_rate_limiting_returns_429(self):
        self.client.post(
            "/api/register",
            json={"full_name": "Rate Test", "email": "rate@example.com", "password": "correct-password-123"},
        )
        self.client.post("/api/logout")

        for idx in range(10):
            r = self.client.post(
                "/api/login",
                json={"email": "rate@example.com", "password": f"wrong-pass-{idx}"},
            )
            self.assertEqual(r.status_code, 401)

        blocked = self.client.post(
            "/api/login",
            json={"email": "rate@example.com", "password": "wrong-pass-final"},
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertIsNotNone(blocked.headers.get("Retry-After"))

    def test_verify_google_id_token_rejects_invalid_claims(self):
        fake_env = {"GOOGLE_CLIENT_ID": "real-client-id-12345.apps.googleusercontent.com"}
        with patch.dict(os.environ, fake_env, clear=False):
            # Wrong audience
            with patch.object(
                oauth_google.google_id_token,
                "verify_oauth2_token",
                return_value={
                    "iss": "https://accounts.google.com",
                    "aud": "different-client-id",
                    "sub": "sub-1",
                    "email": "user@example.com",
                    "email_verified": True,
                    "nonce": "nonce-1",
                },
            ):
                with self.assertRaises(ValueError):
                    oauth_google.verify_google_id_token("tok", expected_nonce="nonce-1")

            # Unverified email
            with patch.object(
                oauth_google.google_id_token,
                "verify_oauth2_token",
                return_value={
                    "iss": "https://accounts.google.com",
                    "aud": fake_env["GOOGLE_CLIENT_ID"],
                    "sub": "sub-1",
                    "email": "user@example.com",
                    "email_verified": False,
                    "nonce": "nonce-1",
                },
            ):
                with self.assertRaises(PermissionError):
                    oauth_google.verify_google_id_token("tok", expected_nonce="nonce-1")

            # Nonce mismatch
            with patch.object(
                oauth_google.google_id_token,
                "verify_oauth2_token",
                return_value={
                    "iss": "https://accounts.google.com",
                    "aud": fake_env["GOOGLE_CLIENT_ID"],
                    "sub": "sub-1",
                    "email": "user@example.com",
                    "email_verified": True,
                    "nonce": "other-nonce",
                },
            ):
                with self.assertRaises(ValueError):
                    oauth_google.verify_google_id_token("tok", expected_nonce="nonce-1")

            # Invalid signature raises
            with patch.object(
                oauth_google.google_id_token,
                "verify_oauth2_token",
                side_effect=ValueError("Wrong number of segments / bad signature"),
            ):
                with self.assertRaises(ValueError):
                    oauth_google.verify_google_id_token("bad-tok", expected_nonce="nonce-1")

    def test_google_oauth_flows_and_safe_password_linking(self):
        # Unconfigured OAuth reports unavailable honestly
        with patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "", "GOOGLE_CLIENT_SECRET": ""}, clear=False):
            prov = self.client.get("/api/auth/providers").get_json()
            self.assertFalse(prov["google_enabled"])
            start_unavail = self.client.get("/api/auth/google/start?format=json")
            self.assertEqual(start_unavail.status_code, 503)

        oauth_env = {
            "GOOGLE_CLIENT_ID": "test-valid-client-id-999.apps.googleusercontent.com",
            "GOOGLE_CLIENT_SECRET": "test-valid-client-secret-999",
        }
        with patch.dict(os.environ, oauth_env, clear=False):
            # 1. Start OAuth stores state & nonce in session
            start = self.client.get("/api/auth/google/start?format=json")
            self.assertEqual(start.status_code, 200)
            auth_url = start.get_json()["authorization_url"]
            self.assertIn("accounts.google.com", auth_url)

            with self.client.session_transaction() as sess:
                state_val = sess["oauth_google"]["state"]

            # 2. Cancelled OAuth handled gracefully
            cancelled = self.client.get("/api/auth/google/callback?error=access_denied&format=json")
            self.assertEqual(cancelled.status_code, 400)
            self.assertEqual(cancelled.get_json()["error_code"], "google_cancelled")

            # Re-init state and simulate new Google sign-in
            self.client.get("/api/auth/google/start?format=json")
            with self.client.session_transaction() as sess:
                state_val = sess["oauth_google"]["state"]

            with patch.object(scholargo_app, "exchange_google_code", return_value={"id_token": "valid-tok"}), \
                 patch.object(
                     scholargo_app,
                     "verify_google_id_token",
                     return_value={
                         "sub": "google-sub-101",
                         "email": "newgoogle@example.com",
                         "email_verified": True,
                         "full_name": "New Google User",
                     },
                 ):
                cb = self.client.get(f"/api/auth/google/callback?state={state_val}&code=authcode1&format=json")
                self.assertEqual(cb.status_code, 201)
                self.assertIn("google", cb.get_json()["user"]["linked_providers"])

            # 3. Replaying used state fails with invalid_state
            replay = self.client.get(f"/api/auth/google/callback?state={state_val}&code=authcode1&format=json")
            self.assertEqual(replay.status_code, 400)
            self.assertEqual(replay.get_json()["error_code"], "invalid_state")

            # 4. Existing password user matching verified Google email requires password confirmation before linking
            client2 = scholargo_app.app.test_client()
            client2.post(
                "/api/register",
                json={"full_name": "Existing User", "email": "existing@example.com", "password": "secret-password-999"},
            )
            client2.post("/api/logout")

            client2.get("/api/auth/google/start?format=json")
            with client2.session_transaction() as sess:
                state2 = sess["oauth_google"]["state"]

            with patch.object(scholargo_app, "exchange_google_code", return_value={"id_token": "tok2"}), \
                 patch.object(
                     scholargo_app,
                     "verify_google_id_token",
                     return_value={
                         "sub": "google-sub-202",
                         "email": "existing@example.com",
                         "email_verified": True,
                         "full_name": "Existing Google Name",
                     },
                 ):
                link_req = client2.get(f"/api/auth/google/callback?state={state2}&code=code2&format=json")
                self.assertEqual(link_req.status_code, 202)
                self.assertEqual(link_req.get_json()["status"], "link_required")

            # Not logged in yet until password confirmed
            self.assertEqual(client2.get("/api/me").status_code, 401)
            wrong_pw = client2.post("/api/auth/google/link", json={"password": "wrong-password"})
            self.assertEqual(wrong_pw.status_code, 401)

            right_pw = client2.post("/api/auth/google/link", json={"password": "secret-password-999"})
            self.assertEqual(right_pw.status_code, 200)
            self.assertIn("google", right_pw.get_json()["user"]["linked_providers"])
            self.assertEqual(client2.get("/api/me").status_code, 200)

    def test_baseline_migration_preserves_users_and_reconciles_swanath(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            disposable_db = Path(tmpdir) / "baseline_copy.db"
            conn = sqlite3.connect(disposable_db)
            conn.executescript(
                """
                CREATE TABLE scholarships (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scheme_code TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    description TEXT NOT NULL,
                    education_levels TEXT NOT NULL,
                    eligible_states TEXT NOT NULL,
                    eligible_courses TEXT NOT NULL,
                    amount TEXT NOT NULL,
                    income_limit_text TEXT NOT NULL,
                    max_family_income REAL,
                    income_limit_inclusive INTEGER,
                    application_open_date TEXT,
                    application_deadline TEXT,
                    application_status TEXT NOT NULL DEFAULT 'date_unverified',
                    official_application_url TEXT NOT NULL,
                    official_source_url TEXT NOT NULL,
                    last_verified TEXT NOT NULL,
                    eligibility_rules TEXT NOT NULL,
                    exceptions TEXT NOT NULL DEFAULT '',
                    verification_notes TEXT NOT NULL DEFAULT '',
                    rules_json TEXT NOT NULL,
                    is_archived INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'student',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE saved_scholarships (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    scholarship_id INTEGER NOT NULL,
                    saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (user_id, scholarship_id)
                );
                CREATE TABLE application_tracker (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    scholarship_id INTEGER NOT NULL,
                    application_status TEXT NOT NULL DEFAULT 'interested',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (user_id, scholarship_id)
                );
                CREATE TABLE admin_audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_user_id INTEGER NOT NULL,
                    record_type TEXT NOT NULL DEFAULT 'scholarship',
                    record_id INTEGER NOT NULL,
                    scheme_code TEXT NOT NULL DEFAULT '',
                    action TEXT NOT NULL,
                    change_summary TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    CHECK (action IN ('create', 'update', 'archive', 'restore'))
                );
                INSERT INTO users (id, full_name, email, password_hash, role)
                VALUES (1, 'Legacy Student', 'legacy@example.com', 'scrypt:dummy', 'student');
                INSERT INTO scholarships (
                    id, scheme_code, name, provider, description, education_levels, eligible_states,
                    eligible_courses, amount, income_limit_text, application_status,
                    official_application_url, official_source_url, last_verified, eligibility_rules, rules_json
                ) VALUES (
                    2, 'AICTE-SWANATH-DIPLOMA', 'AICTE Swanath (Legacy Duplicate)', 'AICTE',
                    'Legacy duplicate row', '["diploma"]', '["All India"]', 'Technical Diploma',
                    'Rs. 50,000', 'Up to 8 lakh', 'date_unverified',
                    'https://scholarships.gov.in/', 'https://www.aicte-india.org/', '2026-01-01',
                    'Orphan/COVID/Martyr ward', '[{"type": "indian_citizen"}]'
                );
                INSERT INTO saved_scholarships (user_id, scholarship_id) VALUES (1, 2);
                INSERT INTO application_tracker (user_id, scholarship_id, application_status) VALUES (1, 2, 'preparing');
                """
            )
            conn.commit()
            conn.close()

            orig_env_db = os.environ.get("SCHOLARGO_DATABASE")
            os.environ["SCHOLARGO_DATABASE"] = str(disposable_db)
            try:
                migrate()
                report = import_catalogue(
                    catalogue_path=PROJECT_ROOT / "backend" / "data" / "scholarships.json",
                    db_path=disposable_db,
                    dry_run=False,
                    create_backup=False,
                )
                self.assertEqual(report["rejected"], [])
            finally:
                if orig_env_db is None:
                    os.environ.pop("SCHOLARGO_DATABASE", None)
                else:
                    os.environ["SCHOLARGO_DATABASE"] = orig_env_db

            verify_conn = sqlite3.connect(disposable_db)
            verify_conn.row_factory = sqlite3.Row
            try:
                self.assertEqual(verify_conn.execute("SELECT COUNT(*) FROM users").fetchone()[0], 1)
                self.assertEqual(verify_conn.execute("SELECT COUNT(*) FROM saved_scholarships WHERE scholarship_id = 2").fetchone()[0], 1)
                self.assertEqual(verify_conn.execute("SELECT COUNT(*) FROM application_tracker WHERE scholarship_id = 2").fetchone()[0], 1)
                self.assertEqual(verify_conn.execute("SELECT COUNT(*) FROM countries").fetchone()[0], 197)

                swanath = verify_conn.execute(
                    "SELECT id, is_archived, record_status FROM scholarships WHERE scheme_code = 'AICTE-SWANATH-DIPLOMA'"
                ).fetchone()
                self.assertIsNotNone(swanath)
                self.assertEqual(swanath["id"], 2)
                self.assertEqual(swanath["is_archived"], 1)
                self.assertEqual(swanath["record_status"], "archived")
            finally:
                verify_conn.close()


    def test_non_dict_and_malformed_json_payloads_return_400(self):
        for endpoint in ("/api/assistant", "/api/assistant/explain", "/api/login", "/api/register"):
            for raw in ('["not", "an", "object"]', '123', '"just-a-string"', 'null', '{bad json'):
                resp = self.client.post(endpoint, data=raw, content_type="application/json")
                self.assertEqual(resp.status_code, 400, f"Expected 400 for {endpoint} with {raw}")
                self.assertEqual(resp.get_json().get("status"), "error")

    def test_nan_and_infinity_numeric_inputs_rejected_cleanly(self):
        from validation import ValidationError, _number

        for bad in ("NaN", "Infinity", "-Infinity", True, False):
            with self.assertRaises(ValidationError):
                _number({"income": bad}, "income", "annual family income", minimum=0, maximum=100000000)

    def test_exchange_google_code_handles_non_dict_and_html_errors(self):
        class FakeResp:
            def __init__(self, status_code, content, json_val=None, raise_json=False):
                self.status_code = status_code
                self.content = content
                self._json_val = json_val
                self._raise_json = raise_json

            def json(self):
                if self._raise_json:
                    raise ValueError("not json")
                return self._json_val

        with patch("oauth_google.requests.post", return_value=FakeResp(502, b"<html>Bad Gateway</html>", raise_json=True)):
            with self.assertRaises(ValueError):
                oauth_google.exchange_google_code("code", "http://localhost:5000/api/auth/google/callback")

        with patch("oauth_google.requests.post", return_value=FakeResp(400, b'["err"]', json_val=["err"])):
            with self.assertRaises(ValueError):
                oauth_google.exchange_google_code("code", "http://localhost:5000/api/auth/google/callback")


if __name__ == "__main__":
    unittest.main()
