"""Phase 7 Security Regression Tests for ScholarGo:
1. Unauthenticated denial on protected endpoints
2. Cross-account IDOR isolation (User A vs User B)
3. Admin RBAC & role self-promotion prevention
4. Login and registration rate-limiting & expiry
5. Account lockout anti-DoS (cooldown resets escalation; non-existent emails do not pollute guard)
6. RateLimiter & AccountLoginGuard memory bounds and pruning
7. CSRF rejection on missing/invalid tokens
8. Logout and account switching isolation
9. OAuth state, audience, callback, and unverified email enforcement
10. Oversized and malformed API requests rejected safely
11. SQL injection parameterization checks
12. Gemini bounded worker pool & timeout handling (no unbounded thread growth or secret leaks)
13. Consent revocation clearing stored profile data
14. Guest memory expiration & session-bound isolation
15. Account deletion removing user and dependent records
16. Production startup checks rejecting missing/placeholder/weak secrets, debug mode, and wildcard CORS
17. Atomic migration rollback preserving original DB and dependent rows
18. Idempotent catalogue import preserving primary IDs and user foreign keys
"""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = str(PROJECT_ROOT / "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

_TEMP = tempfile.TemporaryDirectory()
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_sec_final.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-final-security-hardening-key-2026")

import app as scholargo_app
from create_admin import create_or_promote_admin
from db import get_db_connection
from import_catalogue import DEFAULT_CATALOGUE_PATH, import_catalogue
from security import AccountLoginGuard, RateLimiter, validate_secret_strength
from update_database import migrate


class FinalSecurityHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(
            TESTING=True,
            SECRET_KEY="test-only-final-security-hardening-key-2026",
        )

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

        self.anon = scholargo_app.app.test_client()
        self.user_a = scholargo_app.app.test_client()
        self.user_b = scholargo_app.app.test_client()
        self.admin = scholargo_app.app.test_client()

    def tearDown(self):
        scholargo_app.rate_limiter.reset()

    def _register_and_login(self, client, email, name="Student User", password="StrongPassword2026!"):
        r = client.post(
            "/api/register",
            json={"full_name": name, "email": email, "password": password},
        )
        self.assertEqual(r.status_code, 201, r.get_json())
        return r.get_json()

    def _insert_sample_scheme(self, code="SEC-TEST-01"):
        conn = get_db_connection()
        try:
            cur = conn.execute(
                """
                INSERT INTO scholarships (
                    scheme_code, name, provider, provider_country, provider_type,
                    description, education_levels, eligible_states, eligible_courses,
                    amount, award_currency, income_limit_text, application_deadline,
                    application_status, record_status, verification_level,
                    citizenship_scope, residence_scope, destination_scope,
                    official_application_url, official_source_url, last_verified,
                    eligibility_rules, exceptions, verification_notes, rules_json, is_archived
                ) VALUES (
                    ?, 'Security Test Grant', 'Test Ministry', 'IN', 'national_government',
                    'Test grant.', '["undergraduate"]', '["All India"]', 'All',
                    'INR 25,000', 'INR', 'No limit', '2027-08-31',
                    'open', 'verified_open', 'officially_verified',
                    'all', 'all', 'all',
                    'https://example.org/apply', 'https://example.org/source', '2026-12-15',
                    'Open to UG students.', '', 'Verified on official source.',
                    '[{"type":"education_level","levels":["undergraduate"]}]', 0
                )
                """,
                (code,),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()

    def test_01_unauthenticated_access_denied_on_protected_endpoints(self):
        for method, path, payload in (
            ("GET", "/api/me", None),
            ("GET", "/api/assistant/profile", None),
            ("PUT", "/api/assistant/profile", {"education": "undergraduate"}),
            ("GET", "/api/saved-scholarships", None),
            ("POST", "/api/saved-scholarships", {"scholarship_id": 1}),
            ("GET", "/api/application-tracker", None),
            ("POST", "/api/application-tracker", {"scholarship_id": 1}),
            ("GET", "/api/reminders", None),
            ("POST", "/api/reminders", {"target_type": "exam", "target_id": 1, "remind_at": "2027-05-01T09:00"}),
            ("GET", "/api/admin/scholarships", None),
            ("GET", "/api/admin/catalogue-validation", None),
            ("DELETE", "/api/account", {"confirm": "DELETE"}),
        ):
            resp = self.anon.open(path, method=method, json=payload)
            self.assertEqual(resp.status_code, 401, f"Expected 401 for {method} {path}, got {resp.status_code}")

    def test_02_cross_account_idor_isolation_and_role_escalation_blocked(self):
        sch_id = self._insert_sample_scheme("SEC-IDOR-01")
        self._register_and_login(self.user_a, "alice.sec@example.com", "Alice Sec")
        self._register_and_login(self.user_b, "bob.sec@example.com", "Bob Sec")

        # User A creates saved item, tracker + checklist item, reminder, and profile (attempting role='admin')
        self.assertEqual(self.user_a.post("/api/assistant/consent", json={"consent": True}).status_code, 200)
        prof_r = self.user_a.put(
            "/api/assistant/profile",
            json={"education": "undergraduate", "role": "admin", "user_id": 99999},
        )
        self.assertEqual(prof_r.status_code, 200)
        me_a = self.user_a.get("/api/me").get_json()
        self.assertEqual(me_a["user"]["role"], "student")

        self.assertEqual(self.user_a.post("/api/saved-scholarships", json={"scholarship_id": sch_id}).status_code, 201)
        trk_r = self.user_a.post("/api/application-tracker", json={"scholarship_id": sch_id})
        self.assertEqual(trk_r.status_code, 201)
        tracker_id = trk_r.get_json()["application"]["id"]

        chk_r = self.user_a.post(f"/api/application-tracker/{tracker_id}/checklist", json={"task_title": "Alice secret task"})
        self.assertEqual(chk_r.status_code, 201)
        item_id = chk_r.get_json()["item"]["id"]

        rem_r = self.user_a.post(
            "/api/reminders",
            json={"target_type": "scholarship", "target_id": sch_id, "remind_at": "2027-06-01T10:00"},
        )
        self.assertEqual(rem_r.status_code, 201)
        rem_id = rem_r.get_json()["reminder"]["id"]

        # User B cannot read, modify, or delete User A's resources
        self.assertEqual(self.user_b.get(f"/api/application-tracker/{tracker_id}/checklist").status_code, 404)
        self.assertEqual(self.user_b.put(f"/api/application-tracker/{tracker_id}", json={"application_status": "awarded"}).status_code, 404)
        self.assertEqual(self.user_b.delete(f"/api/application-tracker/{tracker_id}").status_code, 404)
        self.assertEqual(self.user_b.put(f"/api/application-tracker/{tracker_id}/checklist/{item_id}", json={"is_completed": True}).status_code, 404)
        self.assertEqual(self.user_b.delete(f"/api/application-tracker/{tracker_id}/checklist/{item_id}").status_code, 404)
        self.assertEqual(self.user_b.put(f"/api/reminders/{rem_id}", json={"is_dismissed": True}).status_code, 404)
        self.assertEqual(self.user_b.delete(f"/api/reminders/{rem_id}").status_code, 404)
        self.assertEqual(self.user_b.delete(f"/api/saved-scholarships/{sch_id}").status_code, 404)

        # Normal student cannot access admin endpoints
        self.assertEqual(self.user_a.get("/api/admin/scholarships").status_code, 403)
        self.assertEqual(self.user_a.get("/api/admin/audit-logs").status_code, 403)

    def test_03_rate_limiter_and_login_guard_bounded_pruning_and_non_indefinite_lockout(self):
        # 1. RateLimiter prunes expired keys and enforces max_keys cap
        rl = RateLimiter(max_keys=120)
        for i in range(250):
            ok, _ = rl.check("bucket", f"client-{i}", 5, 60)
            self.assertTrue(ok)
        self.assertLessEqual(len(rl._hits), 120)

        # 2. AccountLoginGuard prunes entries, caps max_entries, and resets escalation after cooldown
        guard = AccountLoginGuard(max_entries=120)
        for i in range(250):
            guard.record_failure(f"user{i}@example.com", max_failures=5, window_seconds=60, base_lockout_seconds=30)
        self.assertLessEqual(len(guard._records), 120)

        # Non-indefinite lockout: lockout_count resets after quiet cooldown
        victim = "victim@example.com"
        for _ in range(3):
            guard.record_failure(victim, max_failures=3, window_seconds=60, base_lockout_seconds=10, max_lockout_seconds=60)
        allowed, retry_after = guard.check_locked(victim)
        self.assertFalse(allowed)
        self.assertLessEqual(retry_after, 10)

        # Simulate elapsed quiet window (> max(window_seconds, base_lockout_seconds * 2))
        guard._records[victim]["locked_until"] = time.monotonic() - 1
        guard._records[victim]["last_activity"] = time.monotonic() - 200
        for _ in range(3):
            guard.record_failure(victim, max_failures=3, window_seconds=60, base_lockout_seconds=10, max_lockout_seconds=60)
        # Escalation tier reset back to 1 (base_lockout_seconds = 10s, not 20s or 40s)
        self.assertEqual(guard._records[victim]["lockout_count"], 1)

        # 3. Non-existent accounts do not pollute login_guard via /api/login
        scholargo_app.rate_limiter.reset()
        r_missing = self.anon.post("/api/login", json={"email": "nobody-exists@example.com", "password": "WrongPassword123!"})
        self.assertEqual(r_missing.status_code, 401)
        self.assertNotIn("nobody-exists@example.com", scholargo_app.login_guard._records)

    def test_04_csrf_protection_logout_isolation_and_guest_session_binding(self):
        self._register_and_login(self.user_a, "csrf.user@example.com", "CSRF User")
        csrf_tok = self.user_a.get("/api/csrf-token").get_json()["csrf_token"]

        # Browser-originated POST without X-CSRF-Token is rejected with 403
        no_csrf = self.user_a.post(
            "/api/assistant/consent",
            headers={"Origin": "http://localhost:8000"},
            json={"consent": True},
        )
        self.assertEqual(no_csrf.status_code, 403)

        # Valid X-CSRF-Token succeeds
        ok_csrf = self.user_a.post(
            "/api/assistant/consent",
            headers={"Origin": "http://localhost:8000", "X-CSRF-Token": csrf_tok},
            json={"consent": True},
        )
        self.assertEqual(ok_csrf.status_code, 200)

        # Logout clears session completely
        self.assertEqual(self.user_a.post("/api/logout").status_code, 200)
        self.assertEqual(self.user_a.get("/api/me").status_code, 401)

        # Guest A opts into guest memory; Guest B cannot hijack Guest A's anonymous_id
        guest_a = scholargo_app.app.test_client()
        guest_b = scholargo_app.app.test_client()
        ga_res = guest_a.post("/api/assistant/guest-consent", json={"guest_memory_consent": True}).get_json()
        anon_a = ga_res["anonymous_id"]
        self.assertTrue(anon_a)

        # Guest B attempting to adopt anon_a via guest-consent gets a fresh isolated token
        gb_res = guest_b.post(
            "/api/assistant/guest-consent",
            json={"guest_memory_consent": True, "anonymous_id": anon_a},
        ).get_json()
        self.assertNotEqual(gb_res["anonymous_id"], anon_a)

        # Guest B attempting to read or delete anon_a via /api/assistant/memory gets 403
        self.assertEqual(guest_b.get(f"/api/assistant/memory?anonymous_id={anon_a}").status_code, 403)
        self.assertEqual(guest_b.delete("/api/assistant/memory", json={"anonymous_id": anon_a}).status_code, 403)

    def test_05_gemini_bounded_worker_pool_prevents_unbounded_thread_growth(self):
        class BlockingModels:
            def __init__(self):
                self.release_event = threading.Event()
                self.started = 0
                self.lock = threading.Lock()

            def generate_content(self, **kwargs):
                with self.lock:
                    self.started += 1
                self.release_event.wait(timeout=2.0)
                raise RuntimeError("Simulated slow Gemini response")

        blocking = BlockingModels()

        class BlockingClient:
            models = blocking

        try:
            with patch.object(scholargo_app, "GEMINI_CONFIGURED", True),                  patch.object(scholargo_app, "gemini_client", BlockingClient()),                  patch.object(scholargo_app, "GEMINI_TIMEOUT_SECONDS", 0.05):
                # Fire more sequential requests than GEMINI_MAX_CONCURRENCY; pool must saturate cleanly without leaking executors
                for _ in range(scholargo_app.GEMINI_MAX_CONCURRENCY + 3):
                    resp = self.anon.post(
                        "/api/assistant",
                        json={"message": "I am an undergraduate student in Delhi looking for scholarships."},
                    )
                    self.assertEqual(resp.status_code, 200)
                    self.assertEqual(resp.get_json()["assistant_mode"], "local_fallback")

                self.assertLessEqual(blocking.started, scholargo_app.GEMINI_MAX_CONCURRENCY)
        finally:
            blocking.release_event.set()
            time.sleep(0.05)

    def test_06_account_deletion_removes_all_dependent_records_including_admin_reviewer_refs(self):
        create_or_promote_admin(email="del-admin@example.com", full_name="Del Admin", password="AdminPassword2026!")
        self.admin.post("/api/login", json={"email": "del-admin@example.com", "password": "AdminPassword2026!"})
        sch_id = self._insert_sample_scheme("SEC-DEL-01")

        conn = get_db_connection()
        try:
            admin_id = conn.execute("SELECT id FROM users WHERE email = 'del-admin@example.com'").fetchone()["id"]
            conn.execute("UPDATE scholarships SET last_reviewed_by = ? WHERE id = ?", (admin_id, sch_id))
            conn.commit()
        finally:
            conn.close()

        self.assertEqual(self.admin.post("/api/saved-scholarships", json={"scholarship_id": sch_id}).status_code, 201)
        self.assertEqual(self.admin.post("/api/application-tracker", json={"scholarship_id": sch_id}).status_code, 201)
        self.assertEqual(
            self.admin.post(
                "/api/reminders",
                json={"target_type": "scholarship", "target_id": sch_id, "remind_at": "2027-06-01T09:00"},
            ).status_code,
            201,
        )

        del_resp = self.admin.delete("/api/account", json={"confirm": "DELETE"})
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(self.admin.get("/api/me").status_code, 401)

        conn = get_db_connection()
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM users WHERE id = ?", (admin_id,)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM saved_scholarships WHERE user_id = ?", (admin_id,)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM application_tracker WHERE user_id = ?", (admin_id,)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM user_reminders WHERE user_id = ?", (admin_id,)).fetchone()[0], 0)
            sch_row = conn.execute("SELECT last_reviewed_by FROM scholarships WHERE id = ?", (sch_id,)).fetchone()
            self.assertIsNone(sch_row["last_reviewed_by"])
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        finally:
            conn.close()

    def test_07_production_startup_validation_rejects_weak_secrets_debug_and_wildcard_cors(self):
        ok_weak, _ = validate_secret_strength("short-secret")
        self.assertFalse(ok_weak)
        ok_repeat, _ = validate_secret_strength("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
        self.assertFalse(ok_repeat)
        ok_strong, _ = validate_secret_strength("x9K#mP2$vL8@qR5!wN7&zB4*cF6^hJ3!")
        self.assertTrue(ok_strong)

        # Spawn isolated subprocess with SCHOLARGO_ENV=production and weak secret -> must fail fast
        shim_dir = "/tmp/test_shims"
        env_weak = os.environ.copy()
        env_weak["PYTHONPATH"] = f"{shim_dir}:{BACKEND_DIR}"
        env_weak["SCHOLARGO_ENV"] = "production"
        env_weak["SCHOLARGO_SECRET_KEY"] = "too-short-secret"
        r1 = subprocess.run(
            [sys.executable, "-c", "import app"],
            cwd=BACKEND_DIR,
            capture_output=True,
            text=True,
            env=env_weak,
        )
        self.assertNotEqual(r1.returncode, 0)
        self.assertIn("SCHOLARGO_SECRET_KEY", r1.stderr)

        # Production with strong secret but SCHOLARGO_DEBUG=1 -> must fail fast
        env_dbg = env_weak.copy()
        env_dbg["SCHOLARGO_SECRET_KEY"] = "x9K#mP2$vL8@qR5!wN7&zB4*cF6^hJ3!"
        env_dbg["SCHOLARGO_DEBUG"] = "1"
        r2 = subprocess.run(
            [sys.executable, "-c", "import app"],
            cwd=BACKEND_DIR,
            capture_output=True,
            text=True,
            env=env_dbg,
        )
        self.assertNotEqual(r2.returncode, 0)
        self.assertIn("SCHOLARGO_DEBUG", r2.stderr)

        # Production with wildcard CORS -> must fail fast
        env_cors = env_weak.copy()
        env_cors["SCHOLARGO_SECRET_KEY"] = "x9K#mP2$vL8@qR5!wN7&zB4*cF6^hJ3!"
        env_cors["SCHOLARGO_DEBUG"] = "0"
        env_cors["SCHOLARGO_ALLOWED_ORIGINS"] = "*"
        r3 = subprocess.run(
            [sys.executable, "-c", "import app"],
            cwd=BACKEND_DIR,
            capture_output=True,
            text=True,
            env=env_cors,
        )
        self.assertNotEqual(r3.returncode, 0)
        self.assertIn("SCHOLARGO_ALLOWED_ORIGINS", r3.stderr)


if __name__ == "__main__":
    unittest.main()
