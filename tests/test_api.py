"""API privacy and consent tests. Run with: python -m unittest discover -s tests."""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

_TEMP = tempfile.TemporaryDirectory()
os.environ["SCHOLARGO_DATABASE"] = os.path.join(_TEMP.name, "test_scholargo.db")
os.environ["SCHOLARGO_SECRET_KEY"] = "test-only-secret-key"

import app as scholargo_app
from db import get_db_connection
from update_database import migrate


class ProfilePrivacyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-secret-key")

    def setUp(self):
        migrate()
        connection = get_db_connection()
        try:
            connection.execute("DELETE FROM application_checklist")
            connection.execute("DELETE FROM application_tracker")
            connection.execute("DELETE FROM saved_scholarships")
            connection.execute("DELETE FROM assistant_profiles")
            connection.execute("DELETE FROM users")
            connection.execute("DELETE FROM scholarships")
            connection.commit()
        finally:
            connection.close()
        self.client_a = scholargo_app.app.test_client()
        self.client_b = scholargo_app.app.test_client()
        self._register(self.client_a, "a@example.test")
        self._register(self.client_b, "b@example.test")

    def _register(self, client, email):
        response = client.post("/api/register", json={
            "full_name": "Test Student",
            "email": email,
            "password": "test-password-123"
        })
        self.assertEqual(response.status_code, 201)

    def _details(self, income=0, education="unknown", clear_fields=None):
        fields = {
            "is_scholarship_related": True,
            "education": education,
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
            "board_percentile": -1,
            "cgpa": -1,
            "gate_score": -1,
            "income_rupees": income if income else -1,
            "disability_percent": -1,
            "age_at_admission": -1,
            "clear_fields": clear_fields or []
        }
        return fields

    def _enable_consent(self, client):
        response = client.post("/api/assistant/consent", json={"consent": True})
        self.assertEqual(response.status_code, 200)

    def test_profiles_are_isolated_between_accounts(self):
        self._enable_consent(self.client_a)
        self._enable_consent(self.client_b)

        with patch.object(
            scholargo_app, "interpret_student_message",
            return_value=self._details(income=200000, education="undergraduate")
        ):
            response_a = self.client_a.post("/api/assistant", json={"message": "check my scholarships"})
        self.assertEqual(response_a.status_code, 200)
        self.assertTrue(response_a.get_json()["profile_detected"]["income_provided"])

        with patch.object(
            scholargo_app, "interpret_student_message",
            return_value=self._details()
        ):
            response_b = self.client_b.post("/api/assistant", json={"message": "check my scholarships"})
        self.assertEqual(response_b.status_code, 200)
        self.assertFalse(response_b.get_json()["profile_detected"]["income_provided"])

    def test_disabling_consent_clears_saved_profile(self):
        self._enable_consent(self.client_a)
        with patch.object(
            scholargo_app, "interpret_student_message",
            return_value=self._details(income=200000, education="undergraduate")
        ):
            self.client_a.post("/api/assistant", json={"message": "check my scholarships"})

        response = self.client_a.post("/api/assistant/consent", json={"consent": False})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.get_json()["consent"])

        with patch.object(
            scholargo_app, "interpret_student_message",
            return_value=self._details()
        ):
            check = self.client_a.post("/api/assistant", json={"message": "check my scholarships"})
        self.assertFalse(check.get_json()["profile_detected"]["income_provided"])

    def test_clear_field_removes_only_requested_value(self):
        self._enable_consent(self.client_a)
        with patch.object(
            scholargo_app, "interpret_student_message",
            return_value=self._details(income=200000, education="undergraduate")
        ):
            self.client_a.post("/api/assistant", json={"message": "check my scholarships"})

        with patch.object(
            scholargo_app, "interpret_student_message",
            return_value=self._details(clear_fields=["income_rupees"])
        ):
            response = self.client_a.post("/api/assistant", json={"message": "forget my income"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.get_json()["profile_detected"]["income_provided"])

    def test_saved_and_tracker_records_are_account_scoped(self):
        connection = get_db_connection()
        try:
            cursor = connection.execute(
                """
                INSERT INTO scholarships (
                    scheme_code, name, provider, description,
                    education_levels, eligible_states, eligible_courses,
                    amount, income_limit_text, application_status,
                    official_application_url, official_source_url,
                    last_verified, eligibility_rules, exceptions,
                    verification_notes, rules_json
                )
                VALUES (
                    'TEST-PRIVACY', 'Privacy Test Scholarship', 'Test Provider',
                    'Test record', '["undergraduate"]', '["All India"]',
                    '["All"]', 'Varies', 'Not recorded', 'open',
                    'https://example.test/apply', 'https://example.test/source',
                    '2026-12-01', 'Test only', '', '', '[]'
                )
                """
            )
            scholarship_id = cursor.lastrowid
            connection.commit()
        finally:
            connection.close()

        saved = self.client_a.post(
            "/api/saved-scholarships",
            json={"scholarship_id": scholarship_id}
        )
        self.assertEqual(saved.status_code, 201)

        tracker = self.client_a.post(
            "/api/application-tracker",
            json={"scholarship_id": scholarship_id}
        )
        self.assertEqual(tracker.status_code, 201)

        saved_b = self.client_b.get("/api/saved-scholarships")
        tracker_b = self.client_b.get("/api/application-tracker")
        self.assertEqual(saved_b.status_code, 200)
        self.assertEqual(saved_b.get_json()["count"], 0)
        self.assertEqual(tracker_b.status_code, 200)
        self.assertEqual(tracker_b.get_json()["count"], 0)

    def test_follow_up_short_answer_is_applied_to_the_pending_field(self):
        connection = get_db_connection()
        try:
            connection.execute(
                """
                INSERT INTO scholarships (
                    scheme_code, name, provider, description,
                    education_levels, eligible_states, eligible_courses,
                    amount, income_limit_text, max_family_income,
                    income_limit_inclusive, application_status,
                    official_application_url, official_source_url,
                    last_verified, eligibility_rules, exceptions,
                    verification_notes, rules_json
                )
                VALUES (
                    'TEST-FOLLOWUP', 'Follow-up Test Scholarship', 'Test Provider',
                    'Test record', '["undergraduate"]', '["All India"]',
                    '["All"]', 'Varies', 'Up to Rs. 4.5 lakh', 450000, 1,
                    'open', 'https://example.test/apply', 'https://example.test/source',
                    '2026-12-01', 'Test only', '', '',
                    '[{"type":"education_level","levels":["undergraduate"]},{"type":"income_max","maximum":450000,"inclusive":true}]'
                )
                """
            )
            connection.commit()
        finally:
            connection.close()

        self._enable_consent(self.client_a)
        details = self._details(education="undergraduate")
        details.update({
            "state": "Uttar Pradesh",
            "course": "B.Tech",
            "indian_citizen": "yes"
        })
        with patch.object(
            scholargo_app, "interpret_student_message", return_value=details
        ):
            first = self.client_a.post(
                "/api/assistant",
                json={"message": "Find scholarships for me"}
            )
        self.assertEqual(first.status_code, 200)
        self.assertIn("annual family income", first.get_json()["follow_up_question"].casefold())

        second = self.client_a.post("/api/assistant", json={"message": "2 lakh"})
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.get_json()["profile_detected"]["income_provided"])
        self.assertEqual(second.get_json()["recommendations"][0]["match_status"], "likely_match")

    def test_invalid_assistant_payload_is_rejected(self):
        response = self.client_a.post("/api/assistant", json={"message": " "})
        self.assertEqual(response.status_code, 400)



    def test_renewal_percentage_pending_answer_does_not_overwrite_class12_percentage(self):
        connection = get_db_connection()
        try:
            connection.execute(
                """
                INSERT INTO scholarships (
                    scheme_code, name, provider, description,
                    education_levels, eligible_states, eligible_courses,
                    amount, income_limit_text, application_status,
                    official_application_url, official_source_url,
                    last_verified, eligibility_rules, exceptions,
                    verification_notes, rules_json
                )
                VALUES (
                    'TEST-RENEWAL', 'Renewal Test Scholarship', 'Test Provider',
                    'Test record', '["undergraduate"]', '["All India"]',
                    '["All"]', 'Rs. 12,000', 'Not recorded', 'open',
                    'https://example.test/apply', 'https://example.test/source',
                    '2026-12-09', 'Test only', '', '',
                    '[{"type":"education_level","levels":["undergraduate"]},{"type":"renewal_percentage","minimum":50,"from_year":2}]'
                )
                """
            )
            connection.commit()
        finally:
            connection.close()

        self._enable_consent(self.client_a)
        details = self._details(education="undergraduate")
        details.update({"study_year": 2, "percentage": 88})
        with patch.object(scholargo_app, "interpret_student_message", return_value=details):
            first = self.client_a.post("/api/assistant", json={"message": "I am in 2nd year UG with 88% in Class 12"})
        self.assertEqual(first.status_code, 200)
        self.assertIn("latest annual examination", first.get_json()["follow_up_question"].casefold())

        # Answer with percentage sign; must set renewal_percentage without overwriting Class 12 percentage.
        second = self.client_a.post("/api/assistant", json={"message": "82%"})
        self.assertEqual(second.status_code, 200)
        body = second.get_json()
        self.assertTrue(body["profile_detected"]["renewal_percentage_provided"])
        self.assertTrue(body["profile_detected"]["percentage_provided"])

        conn = get_db_connection()
        try:
            row = conn.execute(
                "SELECT percentage, renewal_percentage, board_percentile FROM assistant_profiles WHERE user_id = (SELECT id FROM users WHERE email = 'a@example.test')"
            ).fetchone()
            self.assertEqual(row["percentage"], 88.0)
            self.assertEqual(row["renewal_percentage"], 82.0)
            self.assertIsNone(row["board_percentile"])
        finally:
            conn.close()

    def test_cgpa_and_gate_disambiguation_never_guesses_unlabelled_number(self):
        connection = get_db_connection()
        try:
            connection.execute(
                """
                INSERT INTO scholarships (
                    scheme_code, name, provider, description,
                    education_levels, eligible_states, eligible_courses,
                    amount, income_limit_text, application_status,
                    official_application_url, official_source_url,
                    last_verified, eligibility_rules, exceptions,
                    verification_notes, rules_json
                )
                VALUES (
                    'TEST-PG-GATE', 'PG GATE/CGPA Test Scholarship', 'Test Provider',
                    'Test record', '["postgraduate"]', '["All India"]',
                    '["Computer Science"]', 'Rs. 6,00,000', 'Not recorded', 'open',
                    'https://example.test/apply', 'https://example.test/source',
                    '2026-12-09', 'Test only', '', '',
                    '[{"type":"education_level","levels":["postgraduate"]},{"type":"gate_or_cgpa","min_cgpa":7.5,"min_gate":550,"max_gate":1000}]'
                )
                """
            )
            connection.commit()
        finally:
            connection.close()

        self._enable_consent(self.client_a)
        details = self._details(education="postgraduate")
        with patch.object(scholargo_app, "interpret_student_message", return_value=details):
            first = self.client_a.post("/api/assistant", json={"message": "PG scholarships for me"})
        self.assertEqual(first.status_code, 200)
        self.assertIn("undergraduate cgpa", first.get_json()["follow_up_question"].casefold())

        # Unlabelled "650" while CGPA is pending must NOT be guessed as GATE score.
        ambiguous = self.client_a.post("/api/assistant", json={"message": "650"})
        self.assertEqual(ambiguous.status_code, 200)
        amb_body = ambiguous.get_json()
        self.assertFalse(amb_body["profile_detected"]["cgpa_provided"])
        self.assertFalse(amb_body["profile_detected"]["gate_score_provided"])
        self.assertIn("gate score 650", amb_body["follow_up_question"].casefold())

        # Explicit labelled GATE score must be accepted without setting CGPA.
        labelled = self.client_a.post("/api/assistant", json={"message": "GATE score 650"})
        self.assertEqual(labelled.status_code, 200)
        lab_body = labelled.get_json()
        self.assertFalse(lab_body["profile_detected"]["cgpa_provided"])
        self.assertTrue(lab_body["profile_detected"]["gate_score_provided"])
        self.assertEqual(lab_body["recommendations"][0]["match_status"], "likely_match")

    def test_no_match_ineligible_results_are_not_labelled_as_recommendations(self):
        connection = get_db_connection()
        try:
            connection.execute(
                """
                INSERT INTO scholarships (
                    scheme_code, name, provider, description,
                    education_levels, eligible_states, eligible_courses,
                    amount, income_limit_text, application_status,
                    official_application_url, official_source_url,
                    last_verified, eligibility_rules, exceptions,
                    verification_notes, rules_json
                )
                VALUES (
                    'TEST-ONLY-SCHOOL', 'School Only Scholarship', 'Test Provider',
                    'Test record', '["school"]', '["All India"]',
                    '["Class 9-10"]', 'Rs. 3,500', 'Not recorded', 'open',
                    'https://example.test/apply', 'https://example.test/source',
                    '2026-12-09', 'School only', '', '',
                    '[{"type":"education_level","levels":["school"]}]'
                )
                """
            )
            connection.commit()
        finally:
            connection.close()

        # /api/scholarships must explicitly mark has_actionable_matches=False
        sch_resp = self.client_a.get("/api/scholarships?education=postgraduate")
        self.assertEqual(sch_resp.status_code, 200)
        sch_json = sch_resp.get_json()
        self.assertFalse(sch_json["has_actionable_matches"])
        self.assertEqual(sch_json["actionable_count"], 0)
        self.assertEqual(sch_json["scholarships"][0]["match_status"], "not_eligible")

        # /api/assistant must NOT label not-eligible results as SCHOLARSHIP RECOMMENDATIONS
        details = self._details(education="postgraduate")
        with patch.object(scholargo_app, "interpret_student_message", return_value=details):
            asst_resp = self.client_a.post("/api/assistant", json={"message": "Check PG scholarships"})
        self.assertEqual(asst_resp.status_code, 200)
        asst_json = asst_resp.get_json()
        self.assertFalse(asst_json["has_actionable_matches"])
        self.assertTrue(asst_json["not_eligible_shown"])
        self.assertNotIn("SCHOLARSHIP RECOMMENDATIONS", asst_json["reply"])
        self.assertIn("NOT ELIGIBLE BASED ON THE INFORMATION PROVIDED", asst_json["reply"])

    def test_fallback_parser_gap_and_pg_yes_no_not_inverted(self):
        no_gap = scholargo_app.interpret_student_message_fallback("I did not take a gap after class 12")
        yes_gap = scholargo_app.interpret_student_message_fallback("Yes I took a gap after class 12")
        self.assertEqual(no_gap["gap_after_class12"], "no")
        self.assertEqual(yes_gap["gap_after_class12"], "yes")

        no_pg = scholargo_app.interpret_student_message_fallback("I do not have a postgraduate degree")
        yes_pg = scholargo_app.interpret_student_message_fallback("Yes I have a master degree")
        self.assertEqual(no_pg["already_has_pg"], "no")
        self.assertEqual(yes_pg["already_has_pg"], "yes")


if __name__ == "__main__":
    unittest.main()
