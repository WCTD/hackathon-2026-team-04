"""Phase 4 tests: verified deadlines API, official exam dates, unverified-date guard, and user-scoped in-app reminders."""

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
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_phase4.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-secret-key")

import app as scholargo_app
from db import get_db_connection
from import_catalogue import import_catalogue
from update_database import migrate


class Phase4DeadlinesAndRemindersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-secret-key")

    def setUp(self):
        migrate()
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
            catalogue_path=PROJECT_ROOT / "backend" / "data" / "scholarships.json",
            db_path=Path(os.environ["SCHOLARGO_DATABASE"]),
            dry_run=False,
            create_backup=False,
        )
        self.assertEqual(report["rejected"], [])
        self.assertEqual(len(report["inserted"]) + len(report["updated"]), 151)

        self.client_a = scholargo_app.app.test_client()
        self.client_b = scholargo_app.app.test_client()
        self.anon_client = scholargo_app.app.test_client()

    def _register(self, client, email, name="Student A", password="strong-password-123"):
        resp = client.post(
            "/api/register",
            json={"full_name": name, "email": email, "password": password},
        )
        self.assertEqual(resp.status_code, 201)
        return resp

    def test_deadlines_api_returns_all_catalogue_items_and_never_counts_down_unverified(self):
        resp = self.anon_client.get("/api/deadlines")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()

        self.assertEqual(data["timezone"], "Asia/Kolkata")
        self.assertEqual(data["summary"]["scholarship_count"], 147)
        self.assertEqual(data["summary"]["exam_count"], 5)
        self.assertEqual(data["summary"]["total_items"], 152)

        items = data["items"]
        self.assertEqual(len(items), 152)

        by_code = {item["code"]: item for item in items}

        # Conflicted HDFC ECSS must stay unverified and have no countdown or confirmed event_date
        hdfc = by_code["hdfc-ecss-ug"]
        self.assertFalse(hdfc["is_date_verified"])
        self.assertIsNone(hdfc["event_date"])
        self.assertIsNone(hdfc["days_remaining"])

        # Unverified exams must also have no countdown
        jee = by_code["jee-main-2027-s1"]
        self.assertFalse(jee["is_date_verified"])
        self.assertIsNone(jee["event_date"])
        self.assertIsNone(jee["days_remaining"])

        # Verified upcoming exam has official source URL, verified flag, and countdown
        gate = by_code["gate-2027"]
        self.assertEqual(gate["item_type"], "exam")
        self.assertTrue(gate["is_date_verified"])
        self.assertEqual(gate["event_date"], "2027-02-06")
        self.assertTrue(gate["official_source_url"].startswith("https://"))
        self.assertIsInstance(gate["days_remaining"], int)

        # Closed scholarship is verified but not counted down
        reliance = by_code["reliance-ug"]
        self.assertTrue(reliance["is_date_verified"])
        self.assertEqual(reliance["date_status"], "closed")
        self.assertIsNone(reliance["days_remaining"])

    def test_reminders_require_verified_dates_and_enforce_user_ownership(self):
        # Unauthenticated blocked
        self.assertEqual(self.anon_client.get("/api/reminders").status_code, 401)
        self.assertEqual(
            self.anon_client.post(
                "/api/reminders",
                json={"target_type": "exam", "target_id": 1, "remind_at": "2027-01-15T09:00"},
            ).status_code,
            401,
        )

        self._register(self.client_a, "rem-a@example.com", "Student A")
        self._register(self.client_b, "rem-b@example.com", "Student B")

        items = self.client_a.get("/api/deadlines").get_json()["items"]
        by_code = {item["code"]: item for item in items}

        # Reject reminder on unverified scholarship (even one with conflicted date in JSON)
        unverified_sch = by_code["hdfc-ecss-ug"]
        resp_bad_sch = self.client_a.post(
            "/api/reminders",
            json={
                "target_type": "scholarship",
                "target_id": unverified_sch["target_id"],
                "remind_at": "2026-12-14T10:00",
            },
        )
        self.assertEqual(resp_bad_sch.status_code, 400)

        # Reject reminder on unverified exam
        unverified_exam = by_code["jee-main-2027-s1"]
        resp_bad_exam = self.client_a.post(
            "/api/reminders",
            json={
                "target_type": "exam",
                "target_id": unverified_exam["target_id"],
                "remind_at": "2027-01-10T10:00",
            },
        )
        self.assertEqual(resp_bad_exam.status_code, 400)

        # Create scheduled reminder on verified GATE 2027
        gate = by_code["gate-2027"]
        future_resp = self.client_a.post(
            "/api/reminders",
            json={
                "target_type": "exam",
                "target_id": gate["target_id"],
                "remind_at": "2099-01-15T09:30",
                "timezone": "Asia/Kolkata",
                "note": "Download GATE admit card",
            },
        )
        self.assertEqual(future_resp.status_code, 201)
        future_rem = future_resp.get_json()["reminder"]
        self.assertEqual(future_rem["status"], "scheduled")
        self.assertEqual(future_rem["target_date"], "2027-02-06")

        # Create due reminder (past timestamp) on verified GATE 2027
        due_resp = self.client_a.post(
            "/api/reminders",
            json={
                "target_type": "exam",
                "target_id": gate["target_id"],
                "remind_at": "2020-01-01T09:00",
                "note": "Review syllabus",
            },
        )
        self.assertEqual(due_resp.status_code, 201)
        due_rem = due_resp.get_json()["reminder"]
        self.assertEqual(due_rem["status"], "due")

        # User A sees 1 due and 2 active
        list_a = self.client_a.get("/api/reminders").get_json()
        self.assertEqual(list_a["count"], 2)
        self.assertEqual(list_a["due_count"], 1)
        self.assertEqual(list_a["active_count"], 2)

        # User B sees 0 reminders and gets 404 on User A's reminder
        self.assertEqual(self.client_b.get("/api/reminders").get_json()["count"], 0)
        self.assertEqual(
            self.client_b.put(
                f"/api/reminders/{due_rem['id']}",
                json={"is_dismissed": True},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client_b.delete(f"/api/reminders/{due_rem['id']}").status_code,
            404,
        )

        # User A dismisses the due reminder -> due_count drops to 0
        dismiss_resp = self.client_a.put(
            f"/api/reminders/{due_rem['id']}",
            json={"is_dismissed": True, "note": "Done reviewing"},
        )
        self.assertEqual(dismiss_resp.status_code, 200)
        self.assertEqual(dismiss_resp.get_json()["reminder"]["status"], "dismissed")

        list_a_after = self.client_a.get("/api/reminders").get_json()
        self.assertEqual(list_a_after["due_count"], 0)
        self.assertEqual(list_a_after["active_count"], 1)

        # User A deletes the dismissed reminder
        del_resp = self.client_a.delete(f"/api/reminders/{due_rem['id']}")
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(self.client_a.get("/api/reminders").get_json()["count"], 1)

    def test_exam_dates_seed_is_idempotent_across_migrations(self):
        conn = get_db_connection()
        try:
            before_ids = [
                (r["exam_code"], r["id"])
                for r in conn.execute("SELECT exam_code, id FROM exam_dates ORDER BY exam_code").fetchall()
            ]
        finally:
            conn.close()

        migrate()

        conn = get_db_connection()
        try:
            after_ids = [
                (r["exam_code"], r["id"])
                for r in conn.execute("SELECT exam_code, id FROM exam_dates ORDER BY exam_code").fetchall()
            ]
        finally:
            conn.close()

        self.assertEqual(len(before_ids), 5)
        self.assertEqual(before_ids, after_ids)


if __name__ == "__main__":
    unittest.main()
