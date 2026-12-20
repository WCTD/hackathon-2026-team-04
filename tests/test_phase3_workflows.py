"""Phase 3 tests: saved unsave/isolation, tracker + checklist CRUD/ownership/cascade, Discover advanced params, and frontend contracts."""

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
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_phase3.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-secret-key")

import app as scholargo_app
from db import get_db_connection
from import_catalogue import import_catalogue
from update_database import migrate


class Phase3WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-secret-key")

    def setUp(self):
        migrate()
        conn = get_db_connection()
        try:
            for table in (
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

        # Import canonical 15-record catalogue
        report = import_catalogue(
            catalogue_path=PROJECT_ROOT / "backend" / "data" / "scholarships.json",
            db_path=Path(os.environ["SCHOLARGO_DATABASE"]),
            dry_run=False,
            create_backup=False,
        )
        self.assertEqual(report["rejected"], [])
        self.assertEqual(len(report["inserted"]) + len(report["updated"]), 151)

        conn = get_db_connection()
        try:
            rows = conn.execute("SELECT id, scheme_code FROM scholarships ORDER BY id ASC").fetchall()
            self.scholarship_ids = {r["scheme_code"]: r["id"] for r in rows}
            self.first_scholarship_id = rows[0]["id"]
        finally:
            conn.close()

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

    def test_saved_scholarships_unsave_and_cross_user_isolation(self):
        # Unauthenticated blocked
        self.assertEqual(self.anon_client.get("/api/saved-scholarships").status_code, 401)
        self.assertEqual(
            self.anon_client.delete(f"/api/saved-scholarships/{self.first_scholarship_id}").status_code,
            401,
        )

        self._register(self.client_a, "saved-a@example.com", "Student A")
        self._register(self.client_b, "saved-b@example.com", "Student B")

        # User A saves a scholarship
        save_resp = self.client_a.post(
            "/api/saved-scholarships",
            json={"scholarship_id": self.first_scholarship_id},
        )
        self.assertIn(save_resp.status_code, (200, 201))

        # Duplicate save does not create duplicate row
        dup_resp = self.client_a.post(
            "/api/saved-scholarships",
            json={"scholarship_id": self.first_scholarship_id},
        )
        self.assertIn(dup_resp.status_code, (200, 201))

        list_a = self.client_a.get("/api/saved-scholarships").get_json()
        self.assertEqual(list_a["count"], 1)
        self.assertEqual(list_a["scholarships"][0]["id"], self.first_scholarship_id)

        # User B cannot delete User A's saved scholarship
        del_b = self.client_b.delete(f"/api/saved-scholarships/{self.first_scholarship_id}")
        self.assertEqual(del_b.status_code, 404)

        # User A still has it saved
        self.assertEqual(self.client_a.get("/api/saved-scholarships").get_json()["count"], 1)

        # User A deletes it
        del_a = self.client_a.delete(f"/api/saved-scholarships/{self.first_scholarship_id}")
        self.assertEqual(del_a.status_code, 200)
        self.assertEqual(self.client_a.get("/api/saved-scholarships").get_json()["count"], 0)

        # Deleting again returns 404
        self.assertEqual(
            self.client_a.delete(f"/api/saved-scholarships/{self.first_scholarship_id}").status_code,
            404,
        )

    def test_tracker_checklist_crud_ownership_and_cascade(self):
        self._register(self.client_a, "tracker-a@example.com", "Student A")
        self._register(self.client_b, "tracker-b@example.com", "Student B")

        # Add scholarship to User A's tracker
        add_resp = self.client_a.post(
            "/api/application-tracker",
            json={"scholarship_id": self.first_scholarship_id},
        )
        self.assertIn(add_resp.status_code, (200, 201))

        # Enriched tracker response includes scheme status, source URL, and checklist summary
        tracker_data = self.client_a.get("/api/application-tracker").get_json()
        self.assertEqual(tracker_data["count"], 1)
        app_entry = tracker_data["applications"][0]
        tracker_id = app_entry["tracker_id"]
        self.assertIn("scholarship_application_status", app_entry)
        self.assertIn("official_source_url", app_entry)
        self.assertEqual(app_entry["checklist"], [])
        self.assertEqual(app_entry["checklist_total"], 0)
        self.assertEqual(app_entry["checklist_completed"], 0)

        # Unauthenticated checklist requests return 401
        self.assertEqual(
            self.anon_client.get(f"/api/application-tracker/{tracker_id}/checklist").status_code,
            401,
        )
        self.assertEqual(
            self.anon_client.post(
                f"/api/application-tracker/{tracker_id}/checklist",
                json={"task_title": "Test"},
            ).status_code,
            401,
        )

        # Empty title rejected
        bad_post = self.client_a.post(
            f"/api/application-tracker/{tracker_id}/checklist",
            json={"task_title": "   "},
        )
        self.assertEqual(bad_post.status_code, 400)

        # Create custom task
        custom_resp = self.client_a.post(
            f"/api/application-tracker/{tracker_id}/checklist",
            json={"task_title": "Confirm bonafide certificate format"},
        )
        self.assertEqual(custom_resp.status_code, 201)
        custom_item = custom_resp.get_json()["item"]
        self.assertEqual(custom_item["task_title"], "Confirm bonafide certificate format")
        self.assertFalse(custom_item["is_completed"])

        # Add generic defaults (idempotent: second call adds 0 duplicates)
        defaults_resp = self.client_a.post(
            f"/api/application-tracker/{tracker_id}/checklist",
            json={"add_generic_defaults": True},
        )
        self.assertEqual(defaults_resp.status_code, 201)
        self.assertEqual(len(defaults_resp.get_json()["items"]), 4)

        defaults_repeat = self.client_a.post(
            f"/api/application-tracker/{tracker_id}/checklist",
            json={"add_generic_defaults": True},
        )
        self.assertEqual(defaults_repeat.status_code, 201)
        self.assertEqual(len(defaults_repeat.get_json()["items"]), 0)

        # Toggle complete + rename custom item
        put_resp = self.client_a.put(
            f"/api/application-tracker/{tracker_id}/checklist/{custom_item['id']}",
            json={
                "task_title": "Confirm bonafide certificate with college office",
                "is_completed": True,
            },
        )
        self.assertEqual(put_resp.status_code, 200)
        updated_item = put_resp.get_json()["item"]
        self.assertTrue(updated_item["is_completed"])
        self.assertEqual(
            updated_item["task_title"],
            "Confirm bonafide certificate with college office",
        )

        # Enriched GET /api/application-tracker reflects 1 of 5 completed
        refreshed = self.client_a.get("/api/application-tracker").get_json()["applications"][0]
        self.assertEqual(refreshed["checklist_total"], 5)
        self.assertEqual(refreshed["checklist_completed"], 1)

        # User B is strictly blocked (404) from reading or modifying User A's checklist
        self.assertEqual(
            self.client_b.get(f"/api/application-tracker/{tracker_id}/checklist").status_code,
            404,
        )
        self.assertEqual(
            self.client_b.post(
                f"/api/application-tracker/{tracker_id}/checklist",
                json={"task_title": "Unauthorized task"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client_b.put(
                f"/api/application-tracker/{tracker_id}/checklist/{custom_item['id']}",
                json={"is_completed": False},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client_b.delete(
                f"/api/application-tracker/{tracker_id}/checklist/{custom_item['id']}"
            ).status_code,
            404,
        )

        # User A deletes custom item -> 4 remain
        del_item = self.client_a.delete(
            f"/api/application-tracker/{tracker_id}/checklist/{custom_item['id']}"
        )
        self.assertEqual(del_item.status_code, 200)
        list_after_del = self.client_a.get(
            f"/api/application-tracker/{tracker_id}/checklist"
        ).get_json()
        self.assertEqual(list_after_del["count"], 4)

        # Deleting the tracker entry cascades to application_checklist
        del_tracker = self.client_a.delete(f"/api/application-tracker/{tracker_id}")
        self.assertEqual(del_tracker.status_code, 200)

        conn = get_db_connection()
        try:
            remaining = conn.execute(
                "SELECT COUNT(*) AS cnt FROM application_checklist WHERE tracker_id = ?",
                (tracker_id,),
            ).fetchone()["cnt"]
            self.assertEqual(remaining, 0)
        finally:
            conn.close()

    def test_discover_advanced_query_parameters(self):
        # AICTE Pragati (female, UG, first year, AICTE-approved, income <= 8L)
        resp = self.client_a.get(
            "/api/scholarships?education=undergraduate&state=Delhi&income=500000"
            "&indian_citizen=yes&gender=female&aicte_approved=yes&study_year=1&study_mode=regular"
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        # All 15 bundled catalogue records are date_unverified or closed, so 0 are open actionable
        self.assertFalse(data["has_actionable_matches"])
        self.assertEqual(data["actionable_count"], 0)
        self.assertGreater(data["eligible_total_count"], 0)
        pragati = next(
            (s for s in data["scholarships"] if s.get("scheme_code") == "aicte-pragati"),
            None,
        )
        self.assertIsNotNone(pragati)
        self.assertNotEqual(pragati["match_status"], "not_eligible")

        # Pre-Matric SC (school, class 9, SC, income <= 2.5L)
        resp_sc = self.client_a.get(
            "/api/scholarships?education=school&state=Uttar%20Pradesh&income=200000"
            "&indian_citizen=yes&category=sc&current_class=9"
        )
        self.assertEqual(resp_sc.status_code, 200)
        sc_scheme = next(
            (s for s in resp_sc.get_json()["scholarships"] if s.get("scheme_code") == "pre-matric-sc-ix-x"),
            None,
        )
        self.assertIsNotNone(sc_scheme)
        self.assertNotEqual(sc_scheme["match_status"], "not_eligible")

        # Invalid numeric bounds rejected with 400
        self.assertEqual(self.client_a.get("/api/scholarships?cgpa=12").status_code, 400)
        self.assertEqual(
            self.client_a.get("/api/scholarships?disability_percent=150").status_code,
            400,
        )

    def test_phase3_frontend_contracts(self):
        discover_html = (PROJECT_ROOT / "frontend" / "pages" / "discover.html").read_text(encoding="utf-8")
        for required_id in (
            'id="scholarshipForm"',
            'id="level"',
            'id="state"',
            'id="course"',
            'id="income"',
            'id="percentage"',
            'id="board_percentile"',
            'id="renewal_percentage"',
            'id="indian_citizen"',
            'id="study_year"',
            'id="study_mode"',
            'id="receives_other_scholarship"',
            'id="results"',
            'id="searchButton"',
            'id="discoveryPortals"',
            'id="advancedCriteriaSection"',
            'id="prefillProfileBar"',
            'id="category"',
            'id="gender"',
            'id="disability_percent"',
            'id="special_circumstance"',
            'id="cgpa"',
            'id="gate_score"',
        ):
            self.assertIn(required_id, discover_html)

        saved_html = (PROJECT_ROOT / "frontend" / "pages" / "saved.html").read_text(encoding="utf-8")
        self.assertIn("../css/style.css", saved_html)

        tracker_html = (PROJECT_ROOT / "frontend" / "pages" / "tracker.html").read_text(encoding="utf-8")
        self.assertIn('id="statusFilter"', tracker_html)
        self.assertIn('id="sortApplications"', tracker_html)


if __name__ == "__main__":
    unittest.main()
