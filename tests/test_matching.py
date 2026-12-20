import os
import sys
import unittest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from matching import match_scholarships, evaluate_rules  # pyright: ignore[reportMissingImports]


def base_profile(**overrides):
    profile = {
        "indian_citizen": "yes",
        "education_level": "undergraduate",
        "state": "Uttar Pradesh",
        "current_class": None,
        "study_year": 1,
        "course": "B.Tech",
        "percentage": None,
        "renewal_percentage": None,
        "board_percentile": None,
        "cgpa": None,
        "gate_score": None,
        "family_income": None,
        "category": None,
        "gender": None,
        "disability_percent": None,
        "special_circumstance": None,
        "study_mode": "regular",
        "aicte_approved": None,
        "notified_premier_institution": None,
        "other_scholarship": None,
        "gap_after_class12": None,
        "age_at_admission": None,
        "recognised_institution": None,
        "already_has_pg": None,
    }
    profile.update(overrides)
    return profile


def scheme(rules, **overrides):
    item = {
        "id": 1,
        "scheme_code": "TEST-SCHEME",
        "name": "Test Scholarship",
        "provider": "Test Provider",
        "rules": rules,
        "application_status": "open",
        "verification_notes": "",
        "last_verified": "2026-12-01",
    }
    item.update(overrides)
    return item


class MatchingTests(unittest.TestCase):
    def test_percentage_is_not_used_as_percentile(self):
        result = match_scholarships(
            base_profile(percentage=85, board_percentile=None),
            [scheme([{"type": "percentile_above", "above": 80}])]
        )[0]
        self.assertNotEqual(result["result_code"], "likely_match")
        self.assertTrue(result["manual_verification"] or result["missing_information"])

    def test_percentile_threshold_is_strictly_above(self):
        at_threshold = match_scholarships(
            base_profile(board_percentile=80),
            [scheme([{"type": "percentile_above", "above": 80}])]
        )[0]
        above_threshold = match_scholarships(
            base_profile(board_percentile=81),
            [scheme([{"type": "percentile_above", "above": 80}])]
        )[0]
        self.assertEqual(at_threshold["result_code"], "not_eligible")
        self.assertEqual(above_threshold["result_code"], "likely_match")

    def test_percentage_rule_uses_percentage(self):
        result = match_scholarships(
            base_profile(percentage=85),
            [scheme([{"type": "percentage_at_least", "minimum": 55}])]
        )[0]
        self.assertEqual(result["result_code"], "likely_match")

    def test_renewal_marks_do_not_reuse_class12_percentage(self):
        rules = [{"type": "renewal_percentage", "minimum": 50, "from_year": 2}]
        class12_only = match_scholarships(
            base_profile(study_year=2, percentage=85, renewal_percentage=None),
            [scheme(rules)]
        )[0]
        renewal_supplied = match_scholarships(
            base_profile(study_year=2, percentage=85, renewal_percentage=45),
            [scheme(rules)]
        )[0]
        self.assertEqual(class12_only["result_code"], "more_information_required")
        self.assertEqual(renewal_supplied["result_code"], "not_eligible")

    def test_income_inclusive_boundary(self):
        result = match_scholarships(
            base_profile(family_income=250000),
            [scheme([{"type": "income_max", "maximum": 250000, "inclusive": True}])]
        )[0]
        self.assertEqual(result["result_code"], "likely_match")

    def test_income_exclusive_boundary(self):
        result = match_scholarships(
            base_profile(family_income=250000),
            [scheme([{"type": "income_max", "maximum": 250000, "inclusive": False}])]
        )[0]
        self.assertEqual(result["result_code"], "not_eligible")

    def test_up_state_alias_matches_uttar_pradesh(self):
        result = match_scholarships(
            base_profile(state="UP"),
            [scheme([{"type": "state_in", "states": ["Uttar Pradesh"]}])]
        )[0]
        self.assertEqual(result["result_code"], "likely_match")

    def test_missing_citizenship_is_a_follow_up_condition(self):
        checks = evaluate_rules(
            [{"type": "indian_citizen"}],
            base_profile(indian_citizen=None)
        )
        self.assertEqual(checks[0].state, "missing")

    def test_malformed_rule_falls_back_to_manual_review(self):
        checks = evaluate_rules(
            [{"type": "income_max"}],
            base_profile(family_income=100000)
        )
        self.assertEqual(len(checks), 1)
        self.assertEqual(checks[0].state, "manual")

    def test_unknown_rule_does_not_crash_matching(self):
        result = match_scholarships(
            base_profile(),
            [scheme([{"type": "future_rule_type"}])]
        )[0]
        self.assertEqual(result["result_code"], "potential_match")
        self.assertTrue(result["manual_verification"])

    def test_open_scheme_ranks_ahead_of_closed_scheme_for_same_match(self):
        open_scheme = scheme(
            [{"type": "education_level", "levels": ["undergraduate"]}],
            scheme_code="OPEN",
            name="Open Scheme",
            application_status="open"
        )
        closed_scheme = scheme(
            [{"type": "education_level", "levels": ["undergraduate"]}],
            scheme_code="CLOSED",
            name="Closed Scheme",
            application_status="closed"
        )
        results = match_scholarships(base_profile(), [closed_scheme, open_scheme])
        self.assertEqual(results[0]["scholarship"]["scheme_code"], "OPEN")



    def test_all_15_json_records_evaluate_without_crash(self):
        import json
        json_path = os.path.join(BACKEND_DIR, "data", "scholarships.json")
        with open(json_path, encoding="utf-8") as handle:
            records = json.load(handle)
        self.assertEqual(len(records), 151)
        results = match_scholarships(base_profile(), records)
        self.assertEqual(len(results), 151)

    def test_date_unverified_scheme_is_flagged_for_manual_verification(self):
        unverified = scheme(
            [{"type": "education_level", "levels": ["undergraduate"]}],
            application_status="date_unverified",
            verification_notes="",
            last_verified="2026-12-09",
        )
        result = match_scholarships(base_profile(), [unverified])[0]
        self.assertEqual(result["result_code"], "potential_match")
        self.assertTrue(any("not yet verified" in note.casefold() for note in result["manual_verification"]))

    def test_gate_or_cgpa_does_not_convert_percentage_and_accepts_either_valid_metric(self):
        rule = [{"type": "gate_or_cgpa", "min_cgpa": 7.5, "min_gate": 550, "max_gate": 1000}]
        pct_only = match_scholarships(base_profile(percentage=90), [scheme(rule)])[0]
        self.assertEqual(pct_only["result_code"], "potential_match")
        self.assertTrue(pct_only["manual_verification"])

        cgpa_ok = match_scholarships(base_profile(cgpa=8.2), [scheme(rule)])[0]
        self.assertEqual(cgpa_ok["result_code"], "likely_match")

        gate_ok = match_scholarships(base_profile(gate_score=650), [scheme(rule)])[0]
        self.assertEqual(gate_ok["result_code"], "likely_match")


if __name__ == "__main__":
    unittest.main()
