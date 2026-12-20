"""Phase 6 end-to-end regression and release verification tests."""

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
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_phase6_e2e.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-secret-key")

import app as scholargo_app
from create_admin import create_or_promote_admin
from db import get_db_connection
from import_catalogue import import_catalogue
from update_database import migrate


class Phase6EndToEndAndReleaseTests(unittest.TestCase):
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
        self.assertEqual(len(report["inserted"]) + len(report["updated"]), 151)

    def test_full_judge_demo_journey_end_to_end(self):
        student = scholargo_app.app.test_client()

        # 1. Register student & verify /api/me
        reg = student.post(
            "/api/register",
            json={
                "full_name": "Demo Student",
                "email": "judge-demo@example.com",
                "password": "demo-password-2026",
            },
        )
        self.assertEqual(reg.status_code, 201)
        me = student.get("/api/me").get_json()
        self.assertEqual(me["user"]["role"], "student")

        # 2. Discover scholarships
        disc = student.get(
            "/api/scholarships?education=undergraduate&state=Delhi&income=400000&indian_citizen=yes"
        ).get_json()
        # Bundled 15-record catalogue has 0 open schemes (13 date_unverified, 2 closed)
        self.assertFalse(disc["has_actionable_matches"])
        self.assertGreater(disc["eligible_total_count"], 0)
        sch_id = disc["scholarships"][0]["id"]

        # 3. Save scholarship & add to tracker
        self.assertIn(
            student.post("/api/saved-scholarships", json={"scholarship_id": sch_id}).status_code,
            (200, 201),
        )
        self.assertIn(
            student.post("/api/application-tracker", json={"scholarship_id": sch_id}).status_code,
            (200, 201),
        )

        # 4. Update tracker status, add checklist items, check one off
        tracker_id = student.get("/api/application-tracker").get_json()["applications"][0]["tracker_id"]
        self.assertEqual(
            student.put(
                f"/api/application-tracker/{tracker_id}",
                json={"application_status": "preparing", "notes": "Gathering income certificate"},
            ).status_code,
            200,
        )
        chk = student.post(
            f"/api/application-tracker/{tracker_id}/checklist",
            json={"task_title": "Verify bonafide certificate"},
        )
        self.assertEqual(chk.status_code, 201)
        chk_id = chk.get_json()["item"]["id"]
        self.assertEqual(
            student.put(
                f"/api/application-tracker/{tracker_id}/checklist/{chk_id}",
                json={"is_completed": True},
            ).status_code,
            200,
        )

        # 5. Deadlines & reminder on verified exam
        deadlines = student.get("/api/deadlines").get_json()
        gate = next(i for i in deadlines["items"] if i["code"] == "gate-2027")
        rem = student.post(
            "/api/reminders",
            json={
                "target_type": "exam",
                "target_id": gate["target_id"],
                "remind_at": "2027-01-20T09:00",
                "note": "Check GATE admit card",
            },
        )
        self.assertEqual(rem.status_code, 201)

        # 6. Impact dashboard reflects aggregate counts without PII
        impact = student.get("/api/impact").get_json()
        self.assertEqual(impact["metrics"]["registered_accounts"], 1)
        self.assertEqual(impact["metrics"]["saved_opportunities_total"], 1)
        self.assertEqual(impact["metrics"]["tracked_applications_total"], 1)
        self.assertEqual(impact["metrics"]["checklist_tasks_completed"], 1)
        self.assertEqual(impact["metrics"]["active_reminders_total"], 1)

        # 7. Student blocked from admin; promoted admin allowed
        self.assertEqual(student.get("/api/admin/scholarships").status_code, 403)
        create_or_promote_admin(email="judge-demo@example.com", promote_existing=True)
        self.assertEqual(student.get("/api/admin/scholarships").status_code, 200)

        # 8. Logout clears session
        self.assertEqual(student.post("/api/logout").status_code, 200)
        self.assertEqual(student.get("/api/me").status_code, 401)

    def test_all_html_pages_pass_design_a11y_and_branding_contracts(self):
        html_files = [PROJECT_ROOT / "frontend" / "index.html"] + sorted(
            (PROJECT_ROOT / "frontend" / "pages").glob("*.html")
        )
        self.assertEqual(len(html_files), 14)

        expected_pages = {
            "index.html",
            "about.html",
            "account.html",
            "admin.html",
            "assistant.html",
            "compare.html",
            "deadlines.html",
            "discover.html",
            "donate.html",
            "impact.html",
            "login.html",
            "saved.html",
            "signup.html",
            "tracker.html",
        }
        self.assertEqual({f.name for f in html_files}, expected_pages)
        self.assertFalse((PROJECT_ROOT / "frontend" / "pages" / "memorial.html").exists(), "memorial.html should be combined into about.html")

        for html_file in html_files:
            content = html_file.read_text(encoding="utf-8")
            self.assertIn('name="viewport"', content, f"Missing viewport in {html_file.name}")
            self.assertIn("style.css", content, f"Missing style.css in {html_file.name}")
            self.assertIn("config.js", content, f"Missing config.js in {html_file.name}")
            self.assertNotIn("i18n.js", content, f"Unexpected i18n.js found in {html_file.name}")
            self.assertIn("app.js", content, f"Missing app.js in {html_file.name}")
            self.assertIn("navigation.js", content, f"Missing navigation.js in {html_file.name}")
            self.assertNotIn("ScholarSaathi", content, f"Legacy brand name found in {html_file.name}")
            self.assertNotIn("team@scholargo.example", content, f"Deprecated placeholder contact URL in {html_file.name}")
            self.assertNotIn("Student Success Stories", content, f"Forbidden feature found in {html_file.name}")
        self.assertFalse((PROJECT_ROOT / "frontend" / "js" / "i18n.js").exists(), "i18n.js should be removed")

        donate_html = (PROJECT_ROOT / "frontend" / "pages" / "donate.html").read_text(encoding="utf-8")
        self.assertIn("Demo only — no real donations or payments are processed", donate_html)
        lower_donate = donate_html.lower()
        for tag in ("<input", "<script"):
            idx = 0
            while True:
                found = lower_donate.find(tag, idx)
                if found == -1:
                    break
                end = lower_donate.find(">", found)
                attrs = lower_donate[found:end] if end != -1 else lower_donate[found:]
                for forbidden_payment in ("card-number", "cvv", "upi", "stripe", "razorpay", "bank_account", "ifsc"):
                    self.assertNotIn(forbidden_payment, attrs)
                idx = found + len(tag)

        about_html = (PROJECT_ROOT / "frontend" / "pages" / "about.html").read_text(encoding="utf-8")
        self.assertNotIn("To be supplied", about_html)
        pos_memorial = about_html.find('id="memorial"')
        pos_creators = about_html.find('id="creators"')
        pos_vision = about_html.find('id="vision"')
        self.assertTrue(0 < pos_memorial < pos_creators < pos_vision, "Expected Memorial -> Creators -> Vision order on about.html")
        for idx in (1, 2, 3):
            self.assertIn(f"creator{idx}Name", about_html)
        self.assertIn("creator-photo", about_html)
        self.assertIn("creator-designation", about_html)
        self.assertIn("creator-quote", about_html)
        self.assertIn("Preyas Maurya", about_html)
        self.assertIn("Blooming in the rotten", about_html)
        self.assertIn("Shreyas Maurya", about_html)
        self.assertIn("Ink fills any illiterate's turmoil when angst is lit by erudition.", about_html)
        self.assertIn("Vedant Tomar", about_html)
        self.assertIn("No pain, No gain!", about_html)
        self.assertIn("Soumil Bains", about_html)
        self.assertIn("Planning and AI development", about_html)
        # Confirm Soumil Bains appears only in the memorial section, not in the creators section
        creators_section = about_html[pos_creators:pos_vision]
        self.assertNotIn("Soumil Bains", creators_section)
        for img_rel in (
            "../images/team/preyas-maurya.jpg",
            "../images/team/shreyas-maurya.jpg",
            "../images/team/soumil-bains.jpg",
            "../images/team/vedant-tomar.jpg",
        ):
            self.assertIn(img_rel, about_html)
            resolved = (PROJECT_ROOT / "frontend" / "pages" / img_rel).resolve()
            self.assertTrue(resolved.exists(), f"Missing team image: {resolved}")

        css = (PROJECT_ROOT / "frontend" / "css" / "style.css").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion", css)
        self.assertIn(".skip-link", css)
        self.assertIn("focus-visible", css)

        reqs = (PROJECT_ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
        for pkg in ("Flask==", "flask-cors==", "Werkzeug==", "python-dotenv==", "google-genai=="):
            self.assertIn(pkg, reqs)


if __name__ == "__main__":
    unittest.main()
