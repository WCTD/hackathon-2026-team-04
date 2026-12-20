"""Phase 5 tests: server-side admin RBAC, catalogue CRUD/validation/archive/audit logs, and privacy-safe aggregate impact dashboard."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = str(PROJECT_ROOT / "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

_TEMP = tempfile.TemporaryDirectory()
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_phase5.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-secret-key")

import app as scholargo_app
from create_admin import create_or_promote_admin
from db import get_db_connection
from import_catalogue import import_catalogue
from update_database import migrate


class Phase5AdminAndImpactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-secret-key")

    def setUp(self):
        migrate()
        conn = get_db_connection()
        try:
            for table in (
                "admin_audit_logs",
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

        report = import_catalogue(
            catalogue_path=PROJECT_ROOT / "backend" / "data" / "scholarships.json",
            db_path=Path(os.environ["SCHOLARGO_DATABASE"]),
            dry_run=False,
            create_backup=False,
        )
        self.assertEqual(report["rejected"], [])

        self.anon_client = scholargo_app.app.test_client()
        self.student_client = scholargo_app.app.test_client()
        self.admin_client = scholargo_app.app.test_client()

    def _valid_scheme_payload(self, scheme_code="test-admin-scheme-2026"):
        return {
            "scheme_code": scheme_code,
            "name": "Test National Merit Scheme",
            "provider": "Ministry of Education",
            "description": "Merit scholarship for undergraduate students.",
            "education_levels": ["undergraduate"],
            "eligible_states": ["All India"],
            "eligible_courses": "All streams",
            "amount": "₹20,000/year",
            "income_limit_text": "Up to ₹4,00,000/year",
            "max_family_income": 400000,
            "income_limit_inclusive": True,
            "application_open_date": "2026-08-01",
            "application_deadline": "2026-12-31",
            "application_status": "open",
            "official_application_url": "https://scholarships.gov.in/",
            "official_source_url": "https://scholarships.gov.in/",
            "last_verified": "2026-12-11",
            "eligibility_rules": "Indian citizens in UG courses with family income up to ₹4 lakh.",
            "exceptions": "Not open to distance-mode students.",
            "verification_notes": "Verified against official NSP guidelines.",
            "rules": [
                {"type": "indian_citizen"}
            ],
        }

    def test_admin_endpoints_reject_anonymous_and_student_users(self):
        # Anonymous -> 401
        self.assertEqual(self.anon_client.get("/api/admin/scholarships").status_code, 401)
        self.assertEqual(self.anon_client.get("/api/admin/audit-logs").status_code, 401)
        self.assertEqual(
            self.anon_client.post("/api/admin/scholarships", json=self._valid_scheme_payload()).status_code,
            401,
        )

        # Register student (even attempting privilege escalation via role='admin' in payload)
        reg = self.student_client.post(
            "/api/register",
            json={
                "full_name": "Regular Student",
                "email": "student-rbac@example.com",
                "password": "student-password-123",
                "role": "admin",
            },
        )
        self.assertEqual(reg.status_code, 201)
        self.assertEqual(reg.get_json()["user"]["role"], "student")

        # Ordinary student -> 403 on all admin endpoints
        self.assertEqual(self.student_client.get("/api/admin/scholarships").status_code, 403)
        self.assertEqual(self.student_client.get("/api/admin/audit-logs").status_code, 403)
        self.assertEqual(
            self.student_client.post("/api/admin/scholarships", json=self._valid_scheme_payload()).status_code,
            403,
        )
        self.assertEqual(
            self.student_client.post("/api/admin/scholarships/1/archive").status_code,
            403,
        )

    def test_admin_crud_validation_archive_restore_and_audit_logs(self):
        created_admin = create_or_promote_admin(
            email="admin-ops@example.com",
            full_name="Catalogue Admin",
            password="admin-strong-password-123",
        )
        self.assertEqual(created_admin["role"], "admin")

        login_resp = self.admin_client.post(
            "/api/login",
            json={"email": "admin-ops@example.com", "password": "admin-strong-password-123"},
        )
        self.assertEqual(login_resp.status_code, 200)
        self.assertEqual(login_resp.get_json()["user"]["role"], "admin")

        # Invalid URL rejected with 400
        bad_payload = self._valid_scheme_payload("bad-url-scheme")
        bad_payload["official_source_url"] = "http://insecure.example.com/"
        bad_resp = self.admin_client.post("/api/admin/scholarships", json=bad_payload)
        self.assertEqual(bad_resp.status_code, 400)

        # Create valid scheme
        create_resp = self.admin_client.post(
            "/api/admin/scholarships",
            json=self._valid_scheme_payload("test-admin-scheme-2026"),
        )
        self.assertEqual(create_resp.status_code, 201)
        new_scheme = create_resp.get_json()["scholarship"]
        scheme_id = new_scheme["id"]

        # Update scheme in place preserving ID
        updated_payload = self._valid_scheme_payload("test-admin-scheme-2026")
        updated_payload["amount"] = "₹25,000/year"
        upd_resp = self.admin_client.put(
            f"/api/admin/scholarships/{scheme_id}",
            json=updated_payload,
        )
        self.assertEqual(upd_resp.status_code, 200)
        self.assertIn("amount", upd_resp.get_json()["changed_fields"])

        # Archive hides scheme from public /api/deadlines
        arch_resp = self.admin_client.post(f"/api/admin/scholarships/{scheme_id}/archive")
        self.assertEqual(arch_resp.status_code, 200)
        public_codes = {
            item["code"]
            for item in self.anon_client.get("/api/deadlines").get_json()["items"]
            if item["item_type"] == "scholarship"
        }
        self.assertNotIn("test-admin-scheme-2026", public_codes)

        # Restore brings it back to public /api/deadlines
        rest_resp = self.admin_client.post(f"/api/admin/scholarships/{scheme_id}/restore")
        self.assertEqual(rest_resp.status_code, 200)
        public_codes_after = {
            item["code"]
            for item in self.anon_client.get("/api/deadlines").get_json()["items"]
            if item["item_type"] == "scholarship"
        }
        self.assertIn("test-admin-scheme-2026", public_codes_after)

        # Audit logs contain create, update, archive, restore
        logs_resp = self.admin_client.get("/api/admin/audit-logs")
        self.assertEqual(logs_resp.status_code, 200)
        actions = [log["action"] for log in logs_resp.get_json()["logs"]]
        for expected in ("create", "update", "archive", "restore"):
            self.assertIn(expected, actions)

    def test_impact_dashboard_is_aggregate_accurate_and_privacy_safe(self):
        # Register a student and create saved + tracker + checklist records
        self.student_client.post(
            "/api/register",
            json={
                "full_name": "Private Student Name",
                "email": "private-student@example.com",
                "password": "student-password-123",
            },
        )
        conn = get_db_connection()
        try:
            first_sch_id = conn.execute("SELECT id FROM scholarships ORDER BY id ASC LIMIT 1").fetchone()["id"]
        finally:
            conn.close()

        self.student_client.post("/api/saved-scholarships", json={"scholarship_id": first_sch_id})
        self.student_client.post("/api/application-tracker", json={"scholarship_id": first_sch_id})

        resp = self.anon_client.get("/api/impact")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        raw_json = json.dumps(data)

        # Privacy check: zero PII in response
        self.assertNotIn("private-student@example.com", raw_json)
        self.assertNotIn("Private Student Name", raw_json)

        metrics = data["metrics"]
        self.assertEqual(metrics["catalogue_scholarships_active"], 147)
        self.assertEqual(metrics["catalogue_scholarships_verified_sources"], 147)
        self.assertEqual(metrics["catalogue_scholarships_recorded_review_metadata"], 2)
        self.assertEqual(metrics["catalogue_scholarships_independently_verified"], 2)
        self.assertEqual(metrics["catalogue_scholarships_archived"], 4)
        self.assertEqual(metrics["official_exam_schedules"], 5)
        self.assertEqual(metrics["registered_accounts"], 1)
        self.assertEqual(metrics["saved_opportunities_total"], 1)
        self.assertEqual(metrics["tracked_applications_total"], 1)
        self.assertEqual(data["tracker_status_breakdown"]["interested"], 1)
        self.assertEqual(len(data["sdg_alignment"]), 2)


if __name__ == "__main__":
    unittest.main()
