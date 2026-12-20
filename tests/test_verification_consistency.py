"""Regression tests for verification_level vs application_status consistency,
single-origin frontend serving, and isolated reviewer demo DB seeding.
"""

import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = str(PROJECT_ROOT / "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

_TEMP = tempfile.TemporaryDirectory()
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_verification_consistency.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-verification-consistency-secret")

import app as scholargo_app
from countries_data import deadline_confidence_for, is_deadline_date_verified
from db import get_db_connection
from import_catalogue import DEFAULT_CATALOGUE_PATH, import_catalogue
from seed_reviewer_demo import DEMO_ADMIN_EMAIL, DEMO_STUDENT_EMAIL, LIVE_DEV_DB, seed_reviewer_demo_database
from update_database import migrate


class VerificationConsistencyAndDeploymentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-verification-consistency-secret")

    def setUp(self):
        scholargo_app.rate_limiter.reset()
        migrate(create_backup=False)
        conn = get_db_connection()
        try:
            for table in (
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
            catalogue_path=DEFAULT_CATALOGUE_PATH,
            db_path=Path(os.environ["SCHOLARGO_DATABASE"]),
            dry_run=False,
            create_backup=False,
        )
        self.assertEqual(report["rejected"], [])
        self.client = scholargo_app.app.test_client()

    def tearDown(self):
        scholargo_app.rate_limiter.reset()
        scholargo_app.app.config["SERVE_FRONTEND"] = False

    def test_shared_date_verification_helper_and_classify_match_availability(self):
        self.assertFalse(is_deadline_date_verified("date_unverified", "open", "2027-06-30"))
        self.assertFalse(is_deadline_date_verified("date_unverified", "upcoming", "2027-06-30"))
        self.assertFalse(is_deadline_date_verified("officially_verified", "open", None))
        self.assertFalse(is_deadline_date_verified("officially_verified", "date_unverified", "2027-06-30"))
        self.assertTrue(is_deadline_date_verified("officially_verified", "open", "2027-06-30"))
        self.assertTrue(is_deadline_date_verified("partially_verified", "upcoming", "2027-09-15"))
        self.assertTrue(is_deadline_date_verified("closed", "closed", "2026-10-15"))
        self.assertEqual(deadline_confidence_for("date_unverified", "open", "2027-06-30"), "unverified")
        self.assertEqual(deadline_confidence_for("officially_verified", "open", "2027-06-30"), "confirmed")
        self.assertEqual(deadline_confidence_for("closed", "closed", "2026-10-15"), "closed")

        unver_open = scholargo_app.classify_match_availability({
            "result_code": "likely_match",
            "scholarship": {
                "application_status": "open",
                "record_status": "verified_open",
                "verification_level": "date_unverified",
                "application_deadline": "2027-05-31",
            },
        })
        self.assertTrue(unver_open["is_open_actionable"])
        self.assertFalse(unver_open["is_open_verified_dates"])
        self.assertFalse(unver_open["is_date_verified"])
        self.assertEqual(unver_open["deadline_confidence"], "unverified")
        self.assertEqual(unver_open["availability_label"], "Listed Open — dates unverified")

        ver_open = scholargo_app.classify_match_availability({
            "result_code": "likely_match",
            "scholarship": {
                "application_status": "open",
                "record_status": "verified_open",
                "verification_level": "officially_verified",
                "application_deadline": "2027-05-31",
            },
        })
        self.assertTrue(ver_open["is_open_actionable"])
        self.assertTrue(ver_open["is_open_verified_dates"])
        self.assertTrue(ver_open["is_date_verified"])
        self.assertEqual(ver_open["deadline_confidence"], "confirmed")
        self.assertEqual(ver_open["availability_label"], "Open now")

        unver_upcoming = scholargo_app.classify_match_availability({
            "result_code": "potential_match",
            "scholarship": {
                "application_status": "upcoming",
                "record_status": "upcoming",
                "verification_level": "date_unverified",
                "application_deadline": "2027-09-30",
            },
        })
        self.assertFalse(unver_upcoming["is_date_verified"])
        self.assertEqual(unver_upcoming["availability_label"], "Listed Upcoming — dates unverified")

    def test_deadlines_impact_discover_and_assistant_consistency_on_catalogue(self):
        dl = self.client.get("/api/deadlines").get_json()
        imp = self.client.get("/api/impact").get_json()

        self.assertEqual(dl["summary"]["scholarships_verified_open_or_upcoming"], 0)
        self.assertEqual(dl["summary"]["listed_open_or_upcoming_unverified"], 144)
        self.assertEqual(
            dl["summary"]["scholarships_verified_open_or_upcoming"],
            imp["metrics"]["catalogue_scholarships_verified_active_dates"],
        )
        self.assertEqual(imp["metrics"]["catalogue_scholarships_listed_open"], 24)
        self.assertEqual(imp["metrics"]["catalogue_scholarships_listed_upcoming"], 120)
        self.assertEqual(imp["metrics"]["catalogue_scholarships_unverified_dates"], 145)
        self.assertEqual(imp["scholarships_by_verification_level"]["date_unverified"], 145)
        self.assertEqual(imp["scholarships_by_application_status"]["open"], 24)
        self.assertEqual(imp["scholarships_by_application_status"]["upcoming"], 120)

        sch_items = [i for i in dl["items"] if i["item_type"] == "scholarship"]
        open_or_up_unver = [i for i in sch_items if i["date_status"] in ("open", "upcoming")]
        self.assertEqual(len(open_or_up_unver), 144)
        for item in open_or_up_unver:
            self.assertFalse(item["is_date_verified"])
            self.assertIsNone(item["days_remaining"])
            self.assertIsNone(item["event_date"])
            self.assertEqual(item["verification_level"], "date_unverified")

        disc = self.client.get("/api/scholarships?per_page=100").get_json()
        self.assertEqual(disc["open_verified_dates_count"], 0)
        for s in disc["scholarships"]:
            if s["application_status"] in ("open", "upcoming"):
                self.assertFalse(s["is_date_verified"])
                self.assertEqual(s["deadline_confidence"], "unverified")

        asst = self.client.post(
            "/api/assistant",
            json={"message": "I am an undergraduate student from India looking for scholarships."},
        ).get_json()
        self.assertEqual(asst["open_verified_dates_count"], 0)
        self.assertGreater(len(asst["recommendations"]), 0)
        for rec in asst["recommendations"]:
            self.assertIn("is_date_verified", rec)
            self.assertIn("verification_level", rec)
            self.assertIn("deadline_confidence", rec)

        first_id = asst["recommendations"][0]["id"]
        exp = self.client.post("/api/assistant/explain", json={"scholarship_id": first_id}).get_json()
        self.assertFalse(exp["verified_facts"]["is_date_verified"])
        self.assertEqual(exp["verified_facts"]["verification_level"], "date_unverified")

    def test_deadlines_and_reminders_distinguish_verified_vs_unverified_scholarships(self):
        # Promote one scholarship to officially_verified and keep another open/date_unverified
        conn = get_db_connection()
        try:
            unver_open = conn.execute(
                """
                SELECT id, scheme_code FROM scholarships
                WHERE application_status = 'open' AND verification_level = 'date_unverified'
                  AND application_deadline IS NOT NULL
                ORDER BY id ASC LIMIT 2
                """
            ).fetchall()
            self.assertEqual(len(unver_open), 2)
            unver_id = unver_open[0]["id"]
            ver_id = unver_open[1]["id"]
            ver_code = unver_open[1]["scheme_code"]
            conn.execute(
                "UPDATE scholarships SET verification_level = 'officially_verified' WHERE id = ?",
                (ver_id,),
            )
            conn.commit()
        finally:
            conn.close()

        dl = self.client.get("/api/deadlines").get_json()
        by_target = {(i["item_type"], i["target_id"]): i for i in dl["items"]}

        unver_dl = by_target[("scholarship", unver_id)]
        self.assertFalse(unver_dl["is_date_verified"])
        self.assertIsNone(unver_dl["days_remaining"])
        self.assertIsNotNone(unver_dl["listed_date"])

        ver_dl = by_target[("scholarship", ver_id)]
        self.assertTrue(ver_dl["is_date_verified"])
        self.assertIsInstance(ver_dl["days_remaining"], int)
        self.assertEqual(ver_dl["code"], ver_code)

        # Register student and test reminder creation
        self.assertEqual(
            self.client.post(
                "/api/register",
                json={"full_name": "Rem Student", "email": "rem-ver@example.com", "password": "strong-password-123"},
            ).status_code,
            201,
        )

        bad_rem = self.client.post(
            "/api/reminders",
            json={"target_type": "scholarship", "target_id": unver_id, "remind_at": "2027-01-15T09:00"},
        )
        self.assertEqual(bad_rem.status_code, 400)

        ok_rem = self.client.post(
            "/api/reminders",
            json={"target_type": "scholarship", "target_id": ver_id, "remind_at": "2027-01-15T09:00"},
        )
        self.assertEqual(ok_rem.status_code, 201)

    def test_single_origin_frontend_serving_and_health_routes(self):
        # Default mode serves JSON at /
        root_json = self.client.get("/")
        self.assertEqual(root_json.status_code, 200)
        self.assertEqual(root_json.get_json()["project"], "ScholarGo")

        scholargo_app.app.config["SERVE_FRONTEND"] = True
        for path in (
            "/",
            "/index.html",
            "/pages/discover.html",
            "/pages/deadlines.html",
            "/pages/impact.html",
            "/pages/assistant.html",
            "/pages/login.html",
            "/js/config.js",
            "/css/style.css",
            "/favicon.svg",
        ):
            with self.client.get(path) as r:
                self.assertEqual(r.status_code, 200, f"Expected 200 for {path}, got {r.status_code}")

        self.assertEqual(self.client.get("/api/health").status_code, 200)
        self.assertEqual(self.client.get("/api/ready").status_code, 200)
        self.assertEqual(self.client.get("/pages/../backend/app.py").status_code, 404)
        self.assertEqual(self.client.get("/pages/.hidden").status_code, 404)

    def test_reviewer_demo_seed_idempotency_and_live_db_protection(self):
        with self.assertRaises(ValueError):
            seed_reviewer_demo_database(db_path=LIVE_DEV_DB, student_password="demo-student-pass-123")

        with tempfile.TemporaryDirectory() as tmpdir:
            demo_db = Path(tmpdir) / "reviewer_demo.db"
            r1 = seed_reviewer_demo_database(db_path=demo_db, student_password="demo-student-pass-123")
            self.assertEqual(r1["scholarships"], 151)
            self.assertEqual(r1["countries"], 197)
            self.assertEqual(r1["exam_dates"], 5)
            self.assertEqual(r1["users"], 1)
            self.assertFalse(r1["admin_seeded"])

            # Re-run idempotently without duplicating rows; optionally add admin
            r2 = seed_reviewer_demo_database(
                db_path=demo_db,
                student_password="demo-student-pass-123",
                admin_password="demo-admin-pass-123",
            )
            self.assertEqual(r2["scholarships"], 151)
            self.assertEqual(r2["users"], 2)
            self.assertTrue(r2["admin_seeded"])

            conn = sqlite3.connect(demo_db)
            try:
                self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
                emails = {row[0] for row in conn.execute("SELECT email FROM users").fetchall()}
                self.assertEqual(emails, {DEMO_STUDENT_EMAIL, DEMO_ADMIN_EMAIL})
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM saved_scholarships").fetchone()[0], 1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM application_tracker").fetchone()[0], 1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM user_reminders").fetchone()[0], 1)
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main()
