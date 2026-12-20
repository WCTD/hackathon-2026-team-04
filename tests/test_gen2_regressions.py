"""Gen2 regression tests covering backend migration, input validation, stale sessions,
admin partial edits, visibility guards, guest consent cleanup, explain lookup, and frontend contracts."""

import json
import os
from pathlib import Path
import re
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
_TEST_DB_PATH = os.path.join(_TEMP.name, "test_gen2_regressions.db")
os.environ.setdefault("SCHOLARGO_DATABASE", _TEST_DB_PATH)
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-gen2-secret-key")

import app as scholargo_app
from create_admin import create_or_promote_admin
from db import SCHEMA_PATH, get_db_connection
from update_database import migrate


class Gen2RegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._env_patch = patch.dict(os.environ, {"SCHOLARGO_DATABASE": _TEST_DB_PATH}, clear=False)
        cls._env_patch.start()
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-gen2-secret-key")

    @classmethod
    def tearDownClass(cls):
        cls._env_patch.stop()

    def setUp(self):
        scholargo_app.rate_limiter.reset()
        migrate(create_backup=False)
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
                "student_citizenships",
                "student_destinations",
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

    def _valid_admin_payload(self, scheme_code="gen2-valid-scheme-2026", name="Gen2 Valid Merit Scheme"):
        return {
            "scheme_code": scheme_code,
            "name": name,
            "provider": "Gen2 Test Foundation",
            "provider_country": "IN",
            "provider_type": "private_foundation",
            "funding_type": "partially_funded",
            "amount": "INR 50,000/year",
            "award_currency": "INR",
            "academic_grading_scale": "percentage_100",
            "education_levels": ["undergraduate"],
            "eligible_states": ["All India"],
            "citizenship_scope": "specific",
            "eligible_citizenships": ["IN"],
            "residence_scope": "specific",
            "eligible_residences": ["IN"],
            "destination_scope": "specific",
            "study_destinations": ["IN"],
            "eligible_courses": "All streams",
            "income_limit_text": "Up to INR 5,00,000/year",
            "max_family_income": 500000,
            "application_status": "open",
            "application_open_date": "2026-01-01",
            "application_deadline": "2027-12-31",
            "deadline_timezone": "Asia/Kolkata",
            "last_verified": "2026-12-15",
            "academic_cycle": "2026-2027",
            "official_application_url": "https://official.example.org/apply",
            "official_source_url": "https://official.example.org/guidelines",
            "description": "Merit-cum-means scholarship for undergraduate students.",
            "eligibility_rules": "Indian citizens enrolled in recognized undergraduate courses.",
            "verification_notes": "Verified against official foundation circular.",
            "rules": [{"type": "education_level", "levels": ["undergraduate"]}],
        }

    def _create_admin_and_login(self, email="gen2-admin@example.com"):
        create_or_promote_admin(
            email=email,
            full_name="Gen2 Admin",
            password="admin-password-1234",
        )
        admin_client = scholargo_app.app.test_client()
        resp = admin_client.post(
            "/api/login",
            json={"email": email, "password": "admin-password-1234"},
        )
        self.assertEqual(resp.status_code, 200)
        return admin_client

    def _register_and_login_student(self, email="gen2-student@example.com", full_name="Gen2 Student"):
        student_client = scholargo_app.app.test_client()
        resp = student_client.post(
            "/api/register",
            json={"full_name": full_name, "email": email, "password": "student-password-1234"},
        )
        self.assertEqual(resp.status_code, 201)
        return student_client

    # 1. Migration Orphan Recovery & FK Diagnostics
    def test_migration_orphan_recovery_and_fk_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orphan_db = Path(tmpdir) / "legacy_orphans.db"
            conn = sqlite3.connect(orphan_db)
            try:
                conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
                conn.execute("PRAGMA foreign_keys = OFF")
                conn.execute(
                    "INSERT OR IGNORE INTO countries (code, name, region) VALUES ('IN', 'India', 'South Asia')"
                )
                conn.execute(
                    """
                    INSERT INTO scholarships (
                        id, scheme_code, name, provider, description,
                        education_levels, eligible_states, eligible_courses,
                        amount, income_limit_text, application_status,
                        official_application_url, official_source_url,
                        last_verified, eligibility_rules, exceptions,
                        verification_notes, rules_json
                    ) VALUES (
                        1, 'orphan-test-scheme', 'Orphan Test Scheme', 'Test Ministry', 'Test desc',
                        '["undergraduate"]', '["All India"]', 'All',
                        'INR 10,000', 'None', 'open',
                        'https://scholarships.gov.in/', 'https://scholarships.gov.in/',
                        '2026-12-01', 'UG', '', 'Checked', '[]'
                    )
                    """
                )
                conn.execute(
                    "INSERT INTO users (id, full_name, email, password_hash, role) VALUES (1, 'Valid User', 'valid@example.com', 'hash', 'student')"
                )
                # Valid user-owned rows (user_id = 1)
                conn.execute("INSERT INTO student_citizenships (user_id, country_code) VALUES (1, 'IN')")
                conn.execute("INSERT INTO assistant_profiles (user_id, education, profile_consent) VALUES (1, 'undergraduate', 1)")
                conn.execute("INSERT INTO account_assistant_history (user_id, role, payload_json) VALUES (1, 'user', '{\"text\":\"hi\"}')")
                conn.execute("INSERT INTO application_tracker (id, user_id, scholarship_id, application_status) VALUES (10, 1, 1, 'interested')")
                conn.execute("INSERT INTO saved_scholarships (user_id, scholarship_id) VALUES (1, 1)")
                conn.execute("INSERT INTO application_checklist (tracker_id, task_title, is_completed) VALUES (10, 'Valid task', 0)")

                # Orphaned child rows referencing missing user_id = 6 (and cascade-linked checklist)
                conn.execute("INSERT INTO student_citizenships (user_id, country_code) VALUES (6, 'IN')")
                conn.execute("INSERT INTO assistant_profiles (user_id, education, profile_consent) VALUES (6, 'postgraduate', 1)")
                conn.execute("INSERT INTO account_assistant_history (user_id, role, payload_json) VALUES (6, 'user', '{\"text\":\"orphan1\"}')")
                conn.execute("INSERT INTO account_assistant_history (user_id, role, payload_json) VALUES (6, 'assistant', '{\"text\":\"orphan2\"}')")
                conn.execute("INSERT INTO application_tracker (id, user_id, scholarship_id, application_status) VALUES (20, 6, 1, 'preparing')")
                conn.execute("INSERT INTO saved_scholarships (user_id, scholarship_id) VALUES (6, 1)")
                conn.execute("INSERT INTO application_checklist (tracker_id, task_title, is_completed) VALUES (20, 'Orphaned task', 0)")
                conn.commit()

                pre_fk = conn.execute("PRAGMA foreign_key_check").fetchall()
                self.assertGreaterEqual(len(pre_fk), 6)
            finally:
                conn.close()

            with patch.dict(os.environ, {"SCHOLARGO_DATABASE": str(orphan_db)}, clear=False):
                migrate(create_backup=False)

            verify_conn = sqlite3.connect(orphan_db)
            try:
                self.assertEqual(verify_conn.execute("PRAGMA foreign_key_check").fetchall(), [])
                # Valid user and rows preserved
                self.assertEqual(verify_conn.execute("SELECT COUNT(*) FROM users WHERE id = 1").fetchone()[0], 1)
                self.assertEqual(verify_conn.execute("SELECT COUNT(*) FROM student_citizenships WHERE user_id = 1").fetchone()[0], 1)
                self.assertEqual(verify_conn.execute("SELECT COUNT(*) FROM assistant_profiles WHERE user_id = 1").fetchone()[0], 1)
                self.assertEqual(verify_conn.execute("SELECT COUNT(*) FROM account_assistant_history WHERE user_id = 1").fetchone()[0], 1)
                self.assertEqual(verify_conn.execute("SELECT COUNT(*) FROM application_tracker WHERE user_id = 1").fetchone()[0], 1)
                self.assertEqual(verify_conn.execute("SELECT COUNT(*) FROM saved_scholarships WHERE user_id = 1").fetchone()[0], 1)
                self.assertEqual(verify_conn.execute("SELECT COUNT(*) FROM application_checklist WHERE tracker_id = 10").fetchone()[0], 1)

                # Orphaned user_id=6 rows and orphaned checklist row pruned
                for tbl in (
                    "student_citizenships",
                    "assistant_profiles",
                    "account_assistant_history",
                    "application_tracker",
                    "saved_scholarships",
                ):
                    self.assertEqual(
                        verify_conn.execute(f"SELECT COUNT(*) FROM {tbl} WHERE user_id = 6").fetchone()[0],
                        0,
                        f"Expected orphaned user_id=6 rows pruned from {tbl}",
                    )
                self.assertEqual(
                    verify_conn.execute("SELECT COUNT(*) FROM application_checklist WHERE tracker_id = 20").fetchone()[0],
                    0,
                )

                # Non-user FK corruption is NOT silently swallowed and raises detailed IntegrityError
                verify_conn.execute("PRAGMA foreign_keys = OFF")
                verify_conn.execute(
                    "INSERT INTO scholarship_sources (scholarship_id, source_url, source_label) VALUES (99999, 'https://bad.example.org/', 'Orphan Source')"
                )
                verify_conn.commit()
            finally:
                verify_conn.close()

            with patch.dict(os.environ, {"SCHOLARGO_DATABASE": str(orphan_db)}, clear=False):
                with self.assertRaises(sqlite3.IntegrityError) as ctx:
                    migrate(create_backup=False)
                self.assertIn("scholarship_sources", str(ctx.exception))

    # 2. Non-String JSON Fields -> 400 (Zero HTTP 500s)
    def test_non_string_json_fields_return_400_without_500(self):
        admin_client = self._create_admin_and_login()
        student_client = self._register_and_login_student()

        create_resp = admin_client.post(
            "/api/admin/scholarships",
            json=self._valid_admin_payload("gen2-typecheck-2026", "Gen2 Typecheck Scheme"),
        )
        self.assertEqual(create_resp.status_code, 201)
        sch_id = create_resp.get_json()["scholarship"]["id"]

        # Create a report & a review so /admin/reports/<id> and /admin/reviews/<id>/moderate can be tested
        rep_resp = student_client.post(
            f"/api/scholarships/{sch_id}/report",
            json={"report_type": "other", "details": "Valid initial report details for typecheck."},
        )
        self.assertEqual(rep_resp.status_code, 201)
        report_id = rep_resp.get_json()["report_id"]

        rev_resp = student_client.post(
            "/api/reviews",
            json={
                "author_name": "Reviewer One",
                "author_role": "Student",
                "comment_text": "Helpful verified scholarship information.",
                "consent_to_publish": True,
            },
        )
        self.assertEqual(rev_resp.status_code, 201)
        review_id = rev_resp.get_json()["review_id"]

        # POST /api/scholarships/<id>/report
        for bad_report in (
            {"report_type": 123, "details": "Valid details over ten characters."},
            {"report_type": ["other"], "details": "Valid details over ten characters."},
            {"report_type": "other", "details": "Valid details over ten characters.", "source_url_suggested": 123},
            {"report_type": "other", "details": 123},
        ):
            with self.subTest(endpoint="report", payload=bad_report):
                r = self.client.post(f"/api/scholarships/{sch_id}/report", json=bad_report)
                self.assertEqual(r.status_code, 400)

        # POST /api/reminders
        for bad_reminder in (
            {"target_type": 123, "target_id": sch_id, "remind_at": "2027-01-01T10:00", "timezone": "UTC"},
            {"target_type": "scholarship", "target_id": sch_id, "remind_at": "2027-01-01T10:00", "timezone": 123},
            {"target_type": "scholarship", "target_id": sch_id, "remind_at": 123, "timezone": "UTC"},
            {"target_type": "scholarship", "target_id": sch_id, "remind_at": "2027-01-01T10:00", "timezone": "UTC", "note": 123},
        ):
            with self.subTest(endpoint="reminders", payload=bad_reminder):
                r = student_client.post("/api/reminders", json=bad_reminder)
                self.assertEqual(r.status_code, 400)

        # POST & PUT /api/admin/scholarships
        invalid_admin_overrides = [
            {"provider": ["Org"]},
            {"provider_country": 123},
            {"application_status": 123},
            {"award_currency": 123},
            {"deadline_timezone": 123},
            {"min_age": "not-a-number"},
            {"max_age": True},
        ]
        for idx, override in enumerate(invalid_admin_overrides):
            post_payload = self._valid_admin_payload(f"gen2-bad-post-{idx}", f"Gen2 Bad Post {idx}")
            post_payload.update(override)
            with self.subTest(endpoint="admin_post", override=override):
                r = admin_client.post("/api/admin/scholarships", json=post_payload)
                self.assertEqual(r.status_code, 400)

            put_payload = self._valid_admin_payload("gen2-typecheck-2026", "Gen2 Typecheck Scheme")
            put_payload.update(override)
            with self.subTest(endpoint="admin_put", override=override):
                r = admin_client.put(f"/api/admin/scholarships/{sch_id}", json=put_payload)
                self.assertEqual(r.status_code, 400)

        # POST /api/admin/scholarships/<id>/verify
        for bad_verify in (
            {"application_status": 123},
            {"last_verified": 123},
            {"application_deadline": 123},
        ):
            with self.subTest(endpoint="admin_verify", payload=bad_verify):
                r = admin_client.post(f"/api/admin/scholarships/{sch_id}/verify", json=bad_verify)
                self.assertEqual(r.status_code, 400)

        # PUT /api/admin/reports/<id>
        r_rep = admin_client.put(f"/api/admin/reports/{report_id}", json={"status": 123})
        self.assertEqual(r_rep.status_code, 400)

        # POST /api/admin/reviews/<id>/moderate
        r_rev = admin_client.post(f"/api/admin/reviews/{review_id}/moderate", json={"action": 123})
        self.assertEqual(r_rev.status_code, 400)

    # 3. Stale Deleted-User Session -> 401 (Zero HTTP 500 FK errors), while GET /api/me returns 404
    def test_stale_deleted_user_session_returns_401_and_me_returns_404(self):
        admin_client = self._create_admin_and_login("gen2-admin-stale@example.com")
        create_resp = admin_client.post(
            "/api/admin/scholarships",
            json=self._valid_admin_payload("gen2-stale-scheme-2026", "Gen2 Stale Session Scheme"),
        )
        self.assertEqual(create_resp.status_code, 201)
        sch_id = create_resp.get_json()["scholarship"]["id"]

        def make_stale_client_b(idx, enable_profile_consent=False):
            email = f"stale-user-{idx}@example.com"
            password = "stale-password-1234"
            client_a = scholargo_app.app.test_client()
            client_b = scholargo_app.app.test_client()
            self.assertEqual(
                client_a.post(
                    "/api/register",
                    json={"full_name": f"Stale User {idx}", "email": email, "password": password},
                ).status_code,
                201,
            )
            self.assertEqual(
                client_b.post(
                    "/api/login",
                    json={"email": email, "password": password},
                ).status_code,
                200,
            )
            if enable_profile_consent:
                self.assertEqual(
                    client_a.post("/api/assistant/consent", json={"consent": True}).status_code,
                    200,
                )
            self.assertEqual(
                client_a.delete("/api/account", json={"confirm": "DELETE"}).status_code,
                200,
            )
            return client_b

        stale_calls = [
            ("POST", "/api/saved-scholarships", {"scholarship_id": sch_id}, False),
            ("POST", "/api/application-tracker", {"scholarship_id": sch_id, "application_status": "interested"}, False),
            ("POST", "/api/assistant/consent", {"consent": True}, False),
            ("POST", "/api/reminders", {"target_type": "scholarship", "target_id": sch_id, "remind_at": "2027-01-01T10:00", "timezone": "UTC"}, False),
            ("PUT", "/api/assistant/profile", {"education": "undergraduate"}, True),
            ("PUT", "/api/account/preferences", {"timezone": "UTC"}, False),
        ]

        for idx, (method, path, payload, need_consent) in enumerate(stale_calls):
            with self.subTest(method=method, path=path):
                client_b = make_stale_client_b(idx, enable_profile_consent=need_consent)
                resp = client_b.open(path, method=method, json=payload)
                self.assertEqual(resp.status_code, 401)
                # Session was cleared so /api/me now reports 401 Not logged in
                self.assertEqual(client_b.get("/api/me").status_code, 401)

        # Verify GET /api/me with an active stale session still returns 404 and clears session
        me_stale_client = make_stale_client_b(99)
        me_resp = me_stale_client.get("/api/me")
        self.assertEqual(me_resp.status_code, 404)
        self.assertEqual(me_stale_client.get("/api/me").status_code, 401)

    # 4. Admin PUT /api/admin/scholarships/<id> Preserves Omitted Metadata & Archive State
    def test_admin_put_preserves_omitted_metadata_and_archive_state(self):
        admin_client = self._create_admin_and_login("gen2-admin-put@example.com")
        enriched_payload = self._valid_admin_payload("gen2-enriched-2026", "Gen2 Enriched Archived Scheme")
        enriched_payload.update({
            "award_amount_min": 50000,
            "award_amount_max": 120000,
            "min_age": 18,
            "max_age": 25,
            "income_limit_inclusive": True,
            "award_period": "per_year",
            "financial_currency": "USD",
            "financial_period": "per_year",
            "tuition_coverage": "100% tuition waiver",
            "living_allowance": "$1,200/month stipend",
            "travel_allowance": "Economy round-trip airfare",
            "other_benefits": "Health insurance included",
            "exceptions": "Not open to part-time or distance mode learners.",
            "required_documents": [
                {
                    "key": "official_transcript",
                    "title": "Official Academic Transcript",
                    "category": "required",
                    "guidance": "Sealed university copy",
                }
            ],
            "sources": [
                {
                    "url": "https://official.example.org/guidelines",
                    "label": "Official Programme Guidelines",
                    "type": "official_guideline",
                    "is_primary": True,
                }
            ],
        })

        create_resp = admin_client.post("/api/admin/scholarships", json=enriched_payload)
        self.assertEqual(create_resp.status_code, 201)
        sch_id = create_resp.get_json()["scholarship"]["id"]

        arch_resp = admin_client.post(f"/api/admin/scholarships/{sch_id}/archive")
        self.assertEqual(arch_resp.status_code, 200)
        self.assertEqual(arch_resp.get_json()["status"], "success")

        # Partial admin.js-style PUT omitting enriched fields, exceptions, required_documents, sources, and archive flags
        partial_admin_js_payload = {
            "scheme_code": "gen2-enriched-2026",
            "name": "Gen2 Enriched Archived Scheme",
            "provider": "Gen2 Test Foundation",
            "provider_country": "IN",
            "provider_type": "private_foundation",
            "funding_type": "partially_funded",
            "amount": "INR 60,000/year (updated)",
            "award_currency": "INR",
            "academic_grading_scale": "percentage_100",
            "education_levels": ["undergraduate"],
            "eligible_states": ["All India"],
            "citizenship_scope": "specific",
            "eligible_citizenships": ["IN"],
            "residence_scope": "specific",
            "eligible_residences": ["IN"],
            "destination_scope": "specific",
            "study_destinations": ["IN"],
            "eligible_courses": "All streams",
            "income_limit_text": "Up to INR 5,00,000/year",
            "max_family_income": 500000,
            "application_status": "open",
            "application_open_date": "2026-01-01",
            "application_deadline": "2027-12-31",
            "deadline_time": None,
            "deadline_timezone": "Asia/Kolkata",
            "verification_level": "officially_verified",
            "last_verified": "2026-12-15",
            "academic_cycle": "2026-2027",
            "official_application_url": "https://official.example.org/apply",
            "official_source_url": "https://official.example.org/guidelines",
            "description": "Updated description while preserving omitted metadata and archive state.",
            "eligibility_rules": "Indian citizens enrolled in recognized undergraduate courses.",
            "verification_notes": "Verified against official foundation circular.",
            "rules_json": json.dumps([{"type": "education_level", "levels": ["undergraduate"]}]),
        }

        put_resp = admin_client.put(f"/api/admin/scholarships/{sch_id}", json=partial_admin_js_payload)
        self.assertEqual(put_resp.status_code, 200)
        updated = put_resp.get_json()["scholarship"]

        self.assertEqual(updated["amount"], "INR 60,000/year (updated)")
        self.assertEqual(updated["award_amount_min"], 50000)
        self.assertEqual(updated["award_amount_max"], 120000)
        self.assertEqual(updated["min_age"], 18)
        self.assertEqual(updated["max_age"], 25)
        self.assertEqual(updated["income_limit_inclusive"], 1)
        self.assertEqual(updated["award_period"], "per_year")
        self.assertEqual(updated["financial_currency"], "USD")
        self.assertEqual(updated["financial_period"], "per_year")
        self.assertEqual(updated["tuition_coverage"], "100% tuition waiver")
        self.assertEqual(updated["living_allowance"], "$1,200/month stipend")
        self.assertEqual(updated["travel_allowance"], "Economy round-trip airfare")
        self.assertEqual(updated["other_benefits"], "Health insurance included")
        self.assertEqual(updated["exceptions"], "Not open to part-time or distance mode learners.")
        self.assertEqual(len(updated["required_documents"]), 1)
        self.assertEqual(updated["required_documents"][0]["title"], "Official Academic Transcript")
        self.assertEqual(len(updated["sources"]), 1)
        self.assertEqual(updated["sources"][0]["url"], "https://official.example.org/guidelines")
        self.assertTrue(updated["is_archived"])
        self.assertEqual(updated["record_status"], "archived")

        conn = get_db_connection()
        try:
            row = conn.execute(
                "SELECT is_archived, record_status FROM scholarships WHERE id = ?",
                (sch_id,),
            ).fetchone()
            self.assertEqual(row["is_archived"], 1)
            self.assertEqual(row["record_status"], "archived")
        finally:
            conn.close()

    # 5. POST /api/scholarships/<id>/report Draft/Archived Guard
    def test_report_draft_under_review_archived_returns_404(self):
        conn = get_db_connection()
        try:
            ids = {}
            for idx, (rec_status, is_arch) in enumerate(
                [("draft", 0), ("under_review", 0), ("archived", 1)],
                start=1,
            ):
                cur = conn.execute(
                    """
                    INSERT INTO scholarships (
                        scheme_code, name, provider, description,
                        education_levels, eligible_states, eligible_courses,
                        amount, income_limit_text, application_status, record_status,
                        official_application_url, official_source_url,
                        last_verified, eligibility_rules, exceptions,
                        verification_notes, rules_json, is_archived
                    ) VALUES (
                        ?, ?, 'Test Ministry', 'Hidden scheme',
                        '["undergraduate"]', '["All India"]', 'All',
                        'INR 20,000', 'None', 'date_unverified', ?,
                        'https://scholarships.gov.in/', 'https://scholarships.gov.in/',
                        '2026-12-01', 'UG', '', 'Internal', '[]', ?
                    )
                    """,
                    (
                        f"hidden-report-{rec_status}-{idx}",
                        f"Hidden Report Scheme {rec_status}",
                        rec_status,
                        is_arch,
                    ),
                )
                ids[rec_status] = cur.lastrowid
            conn.commit()
        finally:
            conn.close()

        for rec_status, sch_id in ids.items():
            with self.subTest(record_status=rec_status):
                resp = self.client.post(
                    f"/api/scholarships/{sch_id}/report",
                    json={"report_type": "other", "details": "Trying to report unpublished scholarship."},
                )
                self.assertEqual(resp.status_code, 404)

    # 6. POST /api/assistant/guest-consent Opt-Out DB Cleanup
    def test_guest_consent_opt_out_deletes_anonymous_memory_without_body_id(self):
        opt_in = self.client.post(
            "/api/assistant/guest-consent",
            json={"guest_memory_consent": True},
        )
        self.assertEqual(opt_in.status_code, 200)
        anon_id = opt_in.get_json()["anonymous_id"]
        self.assertTrue(anon_id)

        chat_resp = self.client.post(
            "/api/assistant",
            json={"message": "I am an undergraduate student from Maharashtra"},
        )
        self.assertEqual(chat_resp.status_code, 200)

        conn = get_db_connection()
        try:
            cnt_before = conn.execute(
                "SELECT COUNT(*) FROM anonymous_assistant_memory WHERE anonymous_id = ?",
                (anon_id,),
            ).fetchone()[0]
            self.assertEqual(cnt_before, 1)
        finally:
            conn.close()

        # Opt out WITHOUT passing anonymous_id in body
        opt_out = self.client.post(
            "/api/assistant/guest-consent",
            json={"guest_memory_consent": False},
        )
        self.assertEqual(opt_out.status_code, 200)
        self.assertFalse(opt_out.get_json()["guest_memory_consent"])
        self.assertIsNone(opt_out.get_json()["anonymous_id"])

        conn = get_db_connection()
        try:
            cnt_after = conn.execute(
                "SELECT COUNT(*) FROM anonymous_assistant_memory WHERE anonymous_id = ?",
                (anon_id,),
            ).fetchone()[0]
            self.assertEqual(cnt_after, 0)
        finally:
            conn.close()

    # 7. POST /api/assistant/explain scheme_code Numeric Non-Collision
    def test_assistant_explain_scheme_code_numeric_non_collision(self):
        admin_client = self._create_admin_and_login("gen2-admin-explain@example.com")
        create_resp = admin_client.post(
            "/api/admin/scholarships",
            json=self._valid_admin_payload("merit-noncollision-2026", "Merit Noncollision Scheme"),
        )
        self.assertEqual(create_resp.status_code, 201)
        sch_id = create_resp.get_json()["scholarship"]["id"]

        int_resp = self.client.post("/api/assistant/explain", json={"scheme_code": sch_id})
        self.assertEqual(int_resp.status_code, 400)

        str_id_resp = self.client.post("/api/assistant/explain", json={"scheme_code": str(sch_id)})
        self.assertEqual(str_id_resp.status_code, 404)

        valid_resp = self.client.post("/api/assistant/explain", json={"scheme_code": "merit-noncollision-2026"})
        self.assertEqual(valid_resp.status_code, 200)
        self.assertEqual(valid_resp.get_json()["verified_facts"]["scheme_code"], "merit-noncollision-2026")

    # 8. Frontend Static Regression Contracts
    def test_frontend_static_regression_contracts(self):
        frontend_dir = PROJECT_ROOT / "frontend"

        # 1) style.css: .assistant-studio-disclosure[open] .notice-banner uses static flow (no position: absolute)
        style_css = (frontend_dir / "css" / "style.css").read_text(encoding="utf-8")
        banner_match = re.search(
            r"\.assistant-studio-disclosure\[open\]\s+\.notice-banner\s*\{([^}]*)\}",
            style_css,
            re.DOTALL,
        )
        self.assertIsNotNone(banner_match, "Expected .assistant-studio-disclosure[open] .notice-banner rule in style.css")
        banner_block = banner_match.group(1)
        self.assertIn("position: static", banner_block)
        self.assertNotIn("position: absolute", banner_block)

        # 2) discover.js: gates /assistant/profile on ScholarGoAuth.ready() + signed-in user
        discover_js = (frontend_dir / "js" / "discover.js").read_text(encoding="utf-8")
        self.assertIn("ScholarGoAuth?.ready", discover_js)
        prefill_idx = discover_js.index("async function checkSavedProfilePrefill")
        prefill_slice = discover_js[prefill_idx : prefill_idx + 1200]
        self.assertIn("ScholarGoAuth.ready()", prefill_slice)
        self.assertIn("if (!user)", prefill_slice)
        self.assertLess(prefill_slice.index("if (!user)"), prefill_slice.index('"/assistant/profile"'))

        # 3) admin.js: Escape key & backdrop click close modalBackdrop
        admin_js = (frontend_dir / "js" / "admin.js").read_text(encoding="utf-8")
        self.assertIn('e.target === modalBackdrop', admin_js)
        self.assertIn('e.key === "Escape"', admin_js)

        # 4) deadlines.js: no window.alert( for logged-out reminders; non-blocking login.html link
        deadlines_js = (frontend_dir / "js" / "deadlines.js").read_text(encoding="utf-8")
        self.assertNotIn("window.alert(", deadlines_js)
        self.assertNotRegex(deadlines_js, r"(?<![.\w])alert\s*\(")
        self.assertIn("login.html", deadlines_js)

        # 5) app.js: ensureSharedFooterLogo() always calls ensureSharedFooterLinks() even when .footer-brand-logo exists
        app_js = (frontend_dir / "js" / "app.js").read_text(encoding="utf-8")
        fn_match = re.search(
            r"function ensureSharedFooterLogo\(\)\s*\{(.*?)\n\s*\}\s*\n\s*function ensureSharedFooterLinks",
            app_js,
            re.DOTALL,
        )
        self.assertIsNotNone(fn_match)
        fn_body = fn_match.group(1)
        self.assertTrue(fn_body.rstrip().endswith("ensureSharedFooterLinks();"))

        # 6) TOS/Privacy file exists and is referenced by index.html and pages/assistant.html
        tos_file = frontend_dir / "legal" / "scholargo-tos-privacy.txt"
        self.assertTrue(tos_file.is_file(), "Expected frontend/legal/scholargo-tos-privacy.txt to exist")
        self.assertGreater(len(tos_file.read_text(encoding="utf-8").strip()), 0)
        index_html = (frontend_dir / "index.html").read_text(encoding="utf-8")
        assistant_html = (frontend_dir / "pages" / "assistant.html").read_text(encoding="utf-8")
        self.assertIn("scholargo-tos-privacy.txt", index_html)
        self.assertIn("scholargo-tos-privacy.txt", assistant_html)


if __name__ == "__main__":
    unittest.main()
