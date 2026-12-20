"""Phase 2 tests: auth/session lifecycle, CORS, profile consent/CRUD, account history isolation, and cross-page nav scripts."""

import os
from pathlib import Path
import secrets
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = str(PROJECT_ROOT / "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

_TEMP = tempfile.TemporaryDirectory()
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_auth_profile.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-secret-key")

import app as scholargo_app
from db import get_db_connection
from update_database import migrate


class AuthProfileAndHistoryTests(unittest.TestCase):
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

        self.client_a = scholargo_app.app.test_client()
        self.client_b = scholargo_app.app.test_client()
        self.anon_client = scholargo_app.app.test_client()

    def _register(self, client, email, name="Student A", password="strong-password-123"):
        resp = client.post("/api/register", json={
            "full_name": name,
            "email": email,
            "password": password,
        })
        self.assertEqual(resp.status_code, 201)
        return resp

    def _details(self, **overrides):
        base = {
            "is_scholarship_related": True,
            "education": "unknown",
            "state": "",
            "course": "",
            "indian_citizen": "unknown",
            "category": "unknown",
            "gender": "unknown",
            "special_circumstance": "unknown",
            "study_mode": "unknown",
            "aicte_approved": "unknown",
            "notified_premier_institution": "unknown",
            "receives_other_scholarship": "unknown",
            "gap_after_class12": "unknown",
            "recognised_institution": "unknown",
            "already_has_pg": "unknown",
            "current_class": -1,
            "study_year": -1,
            "percentage": -1,
            "renewal_percentage": -1,
            "board_percentile": -1,
            "cgpa": -1,
            "gate_score": -1,
            "income_rupees": -1,
            "disability_percent": -1,
            "age_at_admission": -1,
            "clear_fields": [],
        }
        base.update(overrides)
        return base

    def test_register_me_logout_login_and_credentialed_cors(self):
        self._register(self.client_a, "alice@example.test", name="Alice Student")

        me = self.client_a.get("/api/me", headers={"Origin": "http://localhost:8000"})
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.get_json()["user"]["full_name"], "Alice Student")
        self.assertEqual(me.headers.get("Access-Control-Allow-Origin"), "http://localhost:8000")
        self.assertEqual(me.headers.get("Access-Control-Allow-Credentials"), "true")

        out = self.client_a.post("/api/logout")
        self.assertEqual(out.status_code, 200)

        me_after_logout = self.client_a.get("/api/me")
        self.assertEqual(me_after_logout.status_code, 401)

        login = self.client_a.post("/api/login", json={
            "email": "alice@example.test",
            "password": "strong-password-123",
        })
        self.assertEqual(login.status_code, 200)

        me_again = self.client_a.get("/api/me")
        self.assertEqual(me_again.status_code, 200)
        self.assertEqual(me_again.get_json()["user"]["email"], "alice@example.test")

    def test_profile_consent_off_vs_on_and_profile_crud(self):
        self._register(self.client_a, "profile@example.test")

        # Default: consent is off.
        status_off = self.client_a.get("/api/assistant/profile")
        self.assertEqual(status_off.status_code, 200)
        off_json = status_off.get_json()
        self.assertFalse(off_json["consent"])
        self.assertFalse(off_json["has_saved_profile"])
        self.assertIn("off", off_json["explanation"].casefold())

        # PUT while consent is off must be rejected (never silently opt in).
        denied = self.client_a.put("/api/assistant/profile", json={"state": "Delhi"})
        self.assertEqual(denied.status_code, 403)

        # Assistant turn while consent is off must NOT persist to next turn.
        with patch.object(
            scholargo_app, "interpret_student_message",
            return_value=self._details(education="undergraduate", state="Delhi")
        ):
            turn1 = self.client_a.post("/api/assistant", json={"message": "UG in Delhi"})
        self.assertEqual(turn1.status_code, 200)
        self.assertFalse(turn1.get_json()["profile_storage_consent"])

        with patch.object(scholargo_app, "interpret_student_message", return_value=self._details()):
            turn2 = self.client_a.post("/api/assistant", json={"message": "Check again"})
        self.assertIsNone(turn2.get_json()["profile_detected"]["state"])

        # Enable consent -> PUT updates fields -> GET returns them -> DELETE clears them.
        en = self.client_a.post("/api/assistant/consent", json={"consent": True})
        self.assertEqual(en.status_code, 200)
        self.assertTrue(en.get_json()["consent"])

        upd = self.client_a.put("/api/assistant/profile", json={
            "education": "undergraduate",
            "state": "Uttar Pradesh",
            "income_rupees": 250000,
        })
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.get_json()["profile"]["state"], "Uttar Pradesh")
        self.assertEqual(upd.get_json()["profile"]["income_rupees"], 250000.0)

        fetched = self.client_a.get("/api/assistant/profile")
        self.assertEqual(fetched.status_code, 200)
        self.assertTrue(fetched.get_json()["has_saved_profile"])
        self.assertEqual(fetched.get_json()["profile"]["education"], "undergraduate")

        cleared = self.client_a.delete("/api/assistant/profile")
        self.assertEqual(cleared.status_code, 200)
        self.assertFalse(cleared.get_json()["has_saved_profile"])
        self.assertIsNone(cleared.get_json()["profile"]["state"])

    def test_account_conversation_history_is_opt_in_and_isolated(self):
        self._register(self.client_a, "hist_a@example.test", name="User A")
        self._register(self.client_b, "hist_b@example.test", name="User B")

        # Default history_consent is False: turns are not stored.
        with patch.object(scholargo_app, "interpret_student_message", return_value=self._details(education="school")):
            self.client_a.post("/api/assistant", json={"message": "First message without history consent"})
        mem_off = self.client_a.get("/api/assistant/memory").get_json()
        self.assertTrue(mem_off["logged_in"])
        self.assertFalse(mem_off["history_consent"])
        self.assertEqual(mem_off["history"], [])

        # Enable history_consent for User A only.
        en = self.client_a.post("/api/assistant/consent", json={"history_consent": True})
        self.assertEqual(en.status_code, 200)
        self.assertTrue(en.get_json()["history_consent"])

        with patch.object(scholargo_app, "interpret_student_message", return_value=self._details(education="undergraduate")):
            self.client_a.post("/api/assistant", json={"message": "Saved turn for User A"})

        mem_a = self.client_a.get("/api/assistant/memory").get_json()
        self.assertTrue(mem_a["history_consent"])
        self.assertEqual(len(mem_a["history"]), 2)
        self.assertEqual(mem_a["history"][0]["message"], "Saved turn for User A")

        # User B must NEVER see User A's history, even if User B enables history_consent.
        self.client_b.post("/api/assistant/consent", json={"history_consent": True})
        mem_b = self.client_b.get("/api/assistant/memory").get_json()
        self.assertEqual(mem_b["history"], [])

        # Disabling history_consent clears User A's history.
        dis = self.client_a.post("/api/assistant/consent", json={"history_consent": False})
        self.assertEqual(dis.status_code, 200)
        self.assertFalse(dis.get_json()["history_consent"])
        self.assertEqual(self.client_a.get("/api/assistant/memory").get_json()["history"], [])

    def test_anonymous_memory_never_merges_into_logged_in_account(self):
        opt_in = self.anon_client.post(
            "/api/assistant/guest-consent",
            json={"guest_memory_consent": True},
        )
        self.assertEqual(opt_in.status_code, 200)
        anon_id = opt_in.get_json()["anonymous_id"]

        with patch.object(
            scholargo_app, "interpret_student_message",
            return_value=self._details(education="diploma", state="Bihar")
        ):
            anon_resp = self.anon_client.post(
                "/api/assistant",
                json={
                    "message": "Diploma student in Bihar",
                    "anonymous_id": anon_id,
                    "guest_memory_consent": True,
                },
            )
        self.assertEqual(anon_resp.status_code, 200)

        # Anonymous restore works while logged out when opted in.
        anon_mem = self.anon_client.get(f"/api/assistant/memory?anonymous_id={anon_id}").get_json()
        self.assertFalse(anon_mem["logged_in"])
        self.assertEqual(len(anon_mem["history"]), 2)

        # Now register/login on a fresh client and pass the same anonymous_id: must NOT leak or merge!
        self._register(self.client_a, "isolated@example.test")
        self.client_a.post("/api/assistant/consent", json={"consent": True, "history_consent": True})
        acct_mem = self.client_a.get(f"/api/assistant/memory?anonymous_id={anon_id}").get_json()
        self.assertTrue(acct_mem["logged_in"])
        self.assertEqual(acct_mem["history"], [])

        acct_prof = self.client_a.get("/api/assistant/profile").get_json()
        self.assertIsNone(acct_prof["profile"]["state"])

        # Anonymous DELETE clears anonymous session.
        del_anon = self.anon_client.delete(f"/api/assistant/memory?anonymous_id={anon_id}")
        self.assertEqual(del_anon.status_code, 200)
        after_del = self.anon_client.get(f"/api/assistant/memory?anonymous_id={anon_id}").get_json()
        self.assertEqual(after_del["history"], [])

    def test_all_frontend_pages_include_shared_config_auth_and_navigation_scripts(self):
        import re
        index_html = (PROJECT_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        for script in ("config.js", "app.js", "navigation.js"):
            self.assertIsNotNone(
                re.search(rf'src="js/{re.escape(script)}(?:\?v=[^"]+)?"', index_html),
                f"index.html is missing {script}",
            )

        pages_dir = PROJECT_ROOT / "frontend" / "pages"
        page_files = sorted(pages_dir.glob("*.html"))
        self.assertGreaterEqual(len(page_files), 8)
        for page in page_files:
            content = page.read_text(encoding="utf-8")
            for script in ("config.js", "app.js", "navigation.js"):
                self.assertIsNotNone(
                    re.search(rf'src="\.\./js/{re.escape(script)}(?:\?v=[^"]+)?"', content),
                    f"{page.name} is missing {script}",
                )


if __name__ == "__main__":
    unittest.main()
