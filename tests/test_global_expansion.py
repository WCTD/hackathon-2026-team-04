"""Tests for ScholarGo global scholarship expansion features:
- Global eligibility matching (citizenship, residence, destination, 4.0 GPA) & non-conversion rules
- Verification history, official sources, and user correction reports
- Document readiness assistant, checklist pre-fill, and 2-4 scholarship comparison
- Timezone-aware deadlines & non-UTC in-app reminders
- Grounded AI explainer & Hindi framing
- Reviewer feedback moderation, consent, and account preferences/dashboard
"""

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
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_global.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-global-secret-key")

import app as scholargo_app
from create_admin import create_or_promote_admin
from db import get_db_connection
from import_catalogue import import_catalogue
from update_database import migrate


class GlobalExpansionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-global-secret-key")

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
                "student_destinations",
                "student_citizenships",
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

        create_or_promote_admin(
            email="admin-global@example.com",
            full_name="Global Reviewer",
            password="admin-password-2026",
        )
        self.assertEqual(
            self.admin_client.post(
                "/api/login",
                json={"email": "admin-global@example.com", "password": "admin-password-2026"},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.student_client.post(
                "/api/register",
                json={
                    "full_name": "Global Student",
                    "email": "student-global@example.com",
                    "password": "student-password-2026",
                },
            ).status_code,
            201,
        )

    def tearDown(self):
        scholargo_app.rate_limiter.reset()

    def _create_global_scholarship(self):
        payload = {
            "scheme_code": "global-uk-fellowship-2027",
            "name": "Global Postgraduate Stem Fellowship",
            "provider": "Global Academic Council UK",
            "provider_country": "GB",
            "provider_type": "university",
            "description": "Tuition & stipend award for eligible international postgraduate STEM applicants.",
            "education_levels": ["postgraduate"],
            "eligible_states": ["International"],
            "eligible_courses": "Computer Science, Data Science, Electrical Engineering",
            "study_modes": ["regular"],
            "amount": "GBP 15,000/year",
            "award_amount_min": 15000,
            "award_amount_max": 15000,
            "award_currency": "GBP",
            "award_period": "per_year",
            "income_limit_text": "Merit-based (up to USD 40,000 threshold option in guidelines)",
            "max_family_income": None,
            "income_limit_inclusive": None,
            "financial_currency": "GBP",
            "academic_grading_scale": "gpa_4",
            "application_open_date": "2026-09-01",
            "application_deadline": "2027-02-15",
            "deadline_time": "17:00",
            "deadline_timezone": "Europe/London",
            "academic_cycle": "2027-28",
            "application_status": "open",
            "record_status": "verified_open",
            "citizenship_scope": "specific",
            "eligible_citizenships": ["IN", "KE", "NG"],
            "excluded_citizenships": ["US"],
            "residence_scope": "all",
            "destination_scope": "specific",
            "study_destinations": ["GB"],
            "official_application_url": "https://example.ac.uk/fellowship",
            "official_source_url": "https://example.ac.uk/fellowship/rules",
            "last_verified": "2026-12-10",
            "eligibility_rules": "Citizens of IN, KE, or NG studying regular PG STEM in GB with >= 3.5/4.0 GPA.",
            "exceptions": "Not open to distance-learning students.",
            "verification_notes": "Verified cutoff is 17:00 Europe/London.",
            "required_documents": [
                {"key": "passport", "title": "Valid Passport / Citizenship Proof", "category": "required", "guidance": "Bring to provider portal; do not upload to ScholarGo."},
                {"key": "gre", "title": "Optional Research Statement", "category": "optional", "guidance": "Optional unless department requests it."}
            ],
            "rules": [
                {"type": "education_level", "levels": ["postgraduate"]},
                {"type": "gpa_at_least", "minimum": 3.5, "label": "Minimum 4.0 GPA"},
                {"type": "study_mode_in", "modes": ["regular"]},
                {"type": "citizenship_in", "scope": "specific", "countries": ["IN", "KE", "NG"], "excluded": ["US"]},
                {"type": "destination_in", "scope": "specific", "countries": ["GB"]}
            ],
        }
        resp = self.admin_client.post("/api/admin/scholarships", json=payload)
        self.assertEqual(resp.status_code, 201, resp.get_json())
        return resp.get_json()["scholarship"]

    def test_global_matching_and_no_silent_gpa_or_currency_conversion(self):
        global_sch = self._create_global_scholarship()
        sch_id = global_sch["id"]

        # Qualified IN citizen studying PG in GB with 3.7/4.0 GPA matches cleanly
        resp_ok = self.anon_client.get(
            "/api/scholarships?education=postgraduate&citizenship=IN&destination=GB"
            "&gpa_value=3.7&study_mode=regular&provider_country=GB&currency=GBP"
        )
        self.assertEqual(resp_ok.status_code, 200)
        items_ok = resp_ok.get_json()["scholarships"]
        self.assertGreaterEqual(len(items_ok), 1)
        self.assertTrue(any(s["id"] == sch_id for s in items_ok))
        self.assertIn(items_ok[0]["match_status"], ("likely_match", "potential_match"))
        self.assertEqual(items_ok[0]["criteria_failed"], [])
        self.assertEqual(items_ok[0]["missing_information"], [])

        # Providing ONLY 10-pt CGPA 9.5 does NOT auto-convert to 4.0 GPA -> requires manual confirmation
        resp_cgpa = self.anon_client.get(
            "/api/scholarships?education=postgraduate&citizenship=IN&destination=GB"
            "&cgpa=9.5&study_mode=regular&provider_country=GB"
        )
        self.assertEqual(resp_cgpa.status_code, 200)
        cgpa_item = resp_cgpa.get_json()["scholarships"][0]
        self.assertNotEqual(cgpa_item["match_status"], "likely_match")
        self.assertTrue(any("does not automatically convert" in m for m in cgpa_item["manual_verification"]))

        # Excluded citizenship (US) -> Not Eligible
        resp_excl = self.anon_client.get(
            "/api/scholarships?search=Global%20Postgraduate%20Stem%20Fellowship"
            "&education=postgraduate&citizenship=US&destination=GB"
            "&gpa_value=3.9&study_mode=regular&provider_country=GB"
        )
        self.assertEqual(resp_excl.status_code, 200)
        excl_item = resp_excl.get_json()["scholarships"][0]
        self.assertEqual(excl_item["match_status"], "not_eligible")

        # Invalid GPA > 4.0 rejected cleanly with 400
        self.assertEqual(self.anon_client.get("/api/scholarships?gpa_value=4.8").status_code, 400)

    def test_comparison_document_readiness_and_tracker_doc_prefill(self):
        global_sch = self._create_global_scholarship()
        compare_resp = self.anon_client.get(f"/api/scholarships/compare?ids=1,{global_sch['id']}")
        self.assertEqual(compare_resp.status_code, 200)
        cmp_data = compare_resp.get_json()
        self.assertEqual(cmp_data["count"], 2)
        self.assertIn("document_readiness", cmp_data["scholarships"][0])

        # Reject > 4 items
        self.assertEqual(self.anon_client.get("/api/scholarships/compare?ids=1,2,3,4,5").status_code, 400)

        # Document readiness endpoint
        docs_resp = self.anon_client.get(f"/api/scholarships/{global_sch['id']}/documents")
        self.assertEqual(docs_resp.status_code, 200)
        readiness = docs_resp.get_json()["document_readiness"]
        self.assertTrue(len(readiness["required"]) >= 1)
        self.assertTrue(len(readiness["optional"]) >= 1)
        self.assertIn("never collects", readiness["privacy_notice"].lower())

        # Tracker prefill from source-backed documents without duplicates
        trk = self.student_client.post("/api/application-tracker", json={"scholarship_id": global_sch["id"]})
        self.assertEqual(trk.status_code, 201)
        tracker_id = trk.get_json()["application"]["id"]

        chk1 = self.student_client.post(
            f"/api/application-tracker/{tracker_id}/checklist",
            json={"add_scholarship_documents": True},
        )
        self.assertEqual(chk1.status_code, 201)
        added_first = chk1.get_json()["added_count"]
        self.assertGreaterEqual(added_first, 2)

        chk2 = self.student_client.post(
            f"/api/application-tracker/{tracker_id}/checklist",
            json={"add_scholarship_documents": True},
        )
        self.assertEqual(chk2.get_json()["added_count"], 0)

    def test_verification_history_and_issue_reporting_workflow(self):
        global_sch = self._create_global_scholarship()
        sch_id = global_sch["id"]

        # Reject invalid suggested URL scheme (non-https)
        bad_rep = self.anon_client.post(
            f"/api/scholarships/{sch_id}/report",
            json={
                "report_type": "outdated_date",
                "details": "The deadline date moved forward by one week on the university portal.",
                "source_url_suggested": "http://insecure.example.ac.uk/",
            },
        )
        self.assertEqual(bad_rep.status_code, 400)

        # Submit valid report
        good_rep = self.student_client.post(
            f"/api/scholarships/{sch_id}/report",
            json={
                "report_type": "outdated_date",
                "details": "Provider extended deadline cutoff in the official 2027 announcement.",
                "source_url_suggested": "https://example.ac.uk/fellowship/update",
            },
        )
        self.assertEqual(good_rep.status_code, 201)
        report_id = good_rep.get_json()["report_id"]

        # Student forbidden from admin reports
        self.assertEqual(self.student_client.get("/api/admin/reports").status_code, 403)

        # Admin lists and resolves report
        rep_list = self.admin_client.get("/api/admin/reports?status=open").get_json()
        self.assertTrue(any(r["id"] == report_id for r in rep_list["reports"]))

        res_resp = self.admin_client.put(
            f"/api/admin/reports/{report_id}",
            json={"status": "resolved", "admin_resolution_note": "Checked official source."},
        )
        self.assertEqual(res_resp.status_code, 200)

        # Verification history accessible publicly without leaking private reporter emails
        hist_resp = self.anon_client.get(f"/api/scholarships/{sch_id}/verification-history")
        self.assertEqual(hist_resp.status_code, 200)
        hist_data = hist_resp.get_json()
        self.assertGreaterEqual(len(hist_data["history"]), 1)
        self.assertNotIn("student-global@example.com", json.dumps(hist_data))
        self.assertNotIn("admin-global@example.com", json.dumps(hist_data))

    def test_timezone_deadlines_and_non_utc_in_app_reminders(self):
        global_sch = self._create_global_scholarship()

        # Request converted deadlines in America/New_York
        dl_resp = self.anon_client.get("/api/deadlines?tz=America/New_York")
        self.assertEqual(dl_resp.status_code, 200)
        dl_data = dl_resp.get_json()
        self.assertEqual(dl_data["display_timezone"], "America/New_York")

        uk_item = next(i for i in dl_data["items"] if i["code"] == "global-uk-fellowship-2027")
        self.assertTrue(uk_item["is_date_verified"])
        self.assertTrue(uk_item["converted_deadline"]["has_exact_time"])
        # 2027-02-15 17:00 GMT == 12:00 EST (America/New_York)
        self.assertEqual(uk_item["converted_deadline"]["display_time"], "12:00")

        # Date-only Indian scheme never invents cutoff time
        nsp_item = next(i for i in dl_data["items"] if i["item_type"] == "scholarship" and i["is_date_verified"] and not i["source_deadline_time"])
        self.assertFalse(nsp_item["converted_deadline"]["has_exact_time"])

        # Reminder saved with Europe/London timezone reports delivery_channel="in_app_only"
        rem = self.student_client.post(
            "/api/reminders",
            json={
                "target_type": "scholarship",
                "target_id": global_sch["id"],
                "remind_at": "2027-02-01T10:30",
                "timezone": "Europe/London",
                "note": "Check final references",
            },
        )
        self.assertEqual(rem.status_code, 201)
        rem_item = rem.get_json()["reminder"]
        self.assertEqual(rem_item["timezone"], "Europe/London")
        self.assertEqual(rem_item["delivery_channel"], "in_app_only")

        # Invalid timezone rejected with 400
        self.assertEqual(self.anon_client.get("/api/deadlines?tz=Invalid/Nowhere").status_code, 400)

    def test_grounded_ai_explainer_never_claims_eligible_when_missing(self):
        global_sch = self._create_global_scholarship()
        resp = self.anon_client.post(
            "/api/assistant/explain",
            json={"scholarship_id": global_sch["id"], "lang": "hi"},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["lang"], "en")
        self.assertEqual(data["verified_facts"]["name"], global_sch["name"])
        self.assertNotEqual(data["eligibility_assessment"]["result_code"], "likely_match")
        self.assertGreater(len(data["eligibility_assessment"]["missing_information"]), 0)

    def test_reviewer_feedback_consent_moderation_and_preferences(self):
        # Reject feedback without explicit consent
        no_consent = self.anon_client.post(
            "/api/reviews",
            json={
                "author_name": "Judge Tester",
                "comment_text": "Great transparent scholarship workflow overall.",
                "consent_to_publish": False,
            },
        )
        self.assertEqual(no_consent.status_code, 400)

        # Submit consented feedback -> starts as pending and NOT public yet
        ok_sub = self.anon_client.post(
            "/api/reviews",
            json={
                "author_name": "Hackathon Mentor",
                "author_role": "Academic Advisor",
                "comment_text": "Clear separation of percentage, percentile, and 4.0 GPA.",
                "consent_to_publish": True,
            },
        )
        self.assertEqual(ok_sub.status_code, 201)
        review_id = ok_sub.get_json()["review_id"]
        self.assertEqual(self.anon_client.get("/api/reviews").get_json()["count"], 0)

        # Student forbidden from moderating
        self.assertEqual(
            self.student_client.post(f"/api/admin/reviews/{review_id}/moderate", json={"action": "approve"}).status_code,
            403,
        )

        # Admin approves -> becomes public
        mod_ok = self.admin_client.post(
            f"/api/admin/reviews/{review_id}/moderate",
            json={"action": "approve", "moderation_note": "Approved for homepage"},
        )
        self.assertEqual(mod_ok.status_code, 200)
        public_reviews = self.anon_client.get("/api/reviews").get_json()
        self.assertEqual(public_reviews["count"], 1)
        self.assertEqual(public_reviews["reviews"][0]["author_name"], "Hackathon Mentor")

        # Admin hides -> removed from public endpoint
        self.assertEqual(
            self.admin_client.post(f"/api/admin/reviews/{review_id}/moderate", json={"action": "hide"}).status_code,
            200,
        )
        self.assertEqual(self.anon_client.get("/api/reviews").get_json()["count"], 0)

        # Account preferences & dashboard summary
        pref = self.student_client.put(
            "/api/account/preferences",
            json={"preferred_language": "hi", "timezone": "America/New_York"},
        )
        self.assertEqual(pref.status_code, 200)
        me = self.student_client.get("/api/me").get_json()
        self.assertEqual(me["user"]["preferred_language"], "en")
        self.assertEqual(me["user"]["timezone"], "America/New_York")

        dash = self.student_client.get("/api/account/dashboard").get_json()
        self.assertIn("summary", dash)
        self.assertIn("saved_count", dash["summary"])

    def test_non_india_student_skips_indian_criteria_in_discover_and_assistant(self):
        self._create_global_scholarship()

        discover_resp = self.anon_client.get(
            "/api/scholarships?indian_citizen=no&citizenship=CA&education=postgraduate&gpa_value=3.7"
        )
        self.assertEqual(discover_resp.status_code, 200)
        discover_data = discover_resp.get_json()
        self.assertTrue(discover_data.get("is_non_india_student"))

        ai_resp = self.anon_client.post(
            "/api/assistant",
            json={
                "message": "I am an international postgraduate student from Canada with 3.7 GPA looking for scholarships.",
                "profile": {},
            },
        )
        self.assertEqual(ai_resp.status_code, 200)
        ai_data = ai_resp.get_json()
        self.assertTrue(ai_data.get("is_non_india_student"))
        self.assertTrue(ai_data["profile_detected"].get("is_non_india_student"))
        self.assertEqual(ai_data["profile_detected"].get("citizenship_countries"), ["CA"])
        self.assertIn("YOUR INTERNATIONAL STUDENT PROFILE", ai_data["reply"])
        self.assertNotIn("Class 12 percentage:", ai_data["reply"])
        self.assertNotIn("State:", ai_data["reply"])
        self.assertNotIn("Course:", ai_data["reply"])

        followup_resp = self.anon_client.post(
            "/api/assistant",
            json={
                "message": "I am a student from Nigeria looking for postgraduate scholarships.",
                "profile": {},
            },
        )
        self.assertEqual(followup_resp.status_code, 200)
        followup_data = followup_resp.get_json()
        self.assertTrue(followup_data.get("is_non_india_student"))
        fq = (followup_data.get("follow_up_question") or "").lower()
        for india_prompt in ("class 12", "board percentile", "annual family income", "cgpa", "gate", "which state"):
            self.assertNotIn(india_prompt, fq)
        self.assertNotIn("Class 12 percentage:", followup_data.get("reply", ""))
        self.assertNotIn("State:", followup_data.get("reply", ""))
        self.assertNotIn("Course:", followup_data.get("reply", ""))


if __name__ == "__main__":
    unittest.main()
