"""Tests for canonical scholarship catalogue validation and idempotent SQLite import."""

import copy
from datetime import date
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from import_catalogue import (
    DEFAULT_CATALOGUE_PATH,
    import_catalogue,
    validate_catalogue,
)
from matching import match_scholarships
from repository import list_scholarships
from update_database import migrate


def _sample_valid_record(scheme_code="sample-scheme", **overrides):
    record = {
        "scheme_code": scheme_code,
        "name": f"Sample Scholarship ({scheme_code})",
        "provider": "Ministry of Education",
        "description": "Sample test scholarship record.",
        "education_levels": ["undergraduate"],
        "eligible_states": ["All India"],
        "eligible_courses": "Regular undergraduate degree courses",
        "amount": "Rs. 12,000 per year",
        "income_limit_text": "Up to Rs. 4.5 lakh per year",
        "max_family_income": 450000,
        "income_limit_inclusive": 1,
        "application_open_date": "2026-11-01",
        "application_deadline": "2027-01-31",
        "application_status": "open",
        "official_application_url": "https://scholarships.gov.in/",
        "official_source_url": "https://scholarships.gov.in/All-Scholarships",
        "last_verified": "2026-12-09",
        "eligibility_rules": "Undergraduate Indian citizens with income up to Rs. 4.5 lakh.",
        "exceptions": "",
        "verification_notes": "",
        "rules": [
            {"type": "indian_citizen"},
            {"type": "education_level", "levels": ["undergraduate"]},
            {"type": "state_in", "states": ["All India"]},
            {"type": "income_max", "maximum": 450000, "inclusive": True},
        ],
    }
    record.update(overrides)
    return record


class CatalogueImportTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_catalogue.db"
        self.prev_db_env = os.environ.get("SCHOLARGO_DATABASE")
        os.environ["SCHOLARGO_DATABASE"] = str(self.db_path)

    def tearDown(self):
        if self.prev_db_env is None:
            os.environ.pop("SCHOLARGO_DATABASE", None)
        else:
            os.environ["SCHOLARGO_DATABASE"] = self.prev_db_env
        self.temp_dir.cleanup()

    def test_canonical_json_validates_imports_idempotently_and_matches(self):
        first = import_catalogue(
            catalogue_path=DEFAULT_CATALOGUE_PATH,
            db_path=self.db_path,
            reference_date=date(2026, 12, 11),
        )
        self.assertEqual(first["total_in_source"], 151)
        self.assertEqual(len(first["inserted"]), 151)
        self.assertEqual(len(first["updated"]), 0)
        self.assertEqual(len(first["rejected"]), 0)

        # Second run must be completely idempotent and create a backup before touching existing DB.
        second = import_catalogue(
            catalogue_path=DEFAULT_CATALOGUE_PATH,
            db_path=self.db_path,
            reference_date=date(2026, 12, 11),
        )
        self.assertEqual(len(second["inserted"]), 0)
        self.assertEqual(len(second["updated"]), 0)
        self.assertEqual(len(second["unchanged"]), 151)
        self.assertEqual(len(second["rejected"]), 0)
        self.assertIsNotNone(second["backup_path"])
        self.assertTrue(Path(second["backup_path"]).exists())

        # Every imported record decodes structured rules as a list and runs through matching.py cleanly.
        records = list_scholarships()
        self.assertEqual(len(records), 147)
        for rec in records:
            self.assertIsInstance(rec["rules"], list)
            self.assertGreater(len(rec["rules"]), 0)

        empty_profile = {
            k: None
            for k in (
                "indian_citizen", "education_level", "state", "current_class",
                "study_year", "course", "percentage", "renewal_percentage",
                "board_percentile", "cgpa", "gate_score", "family_income",
                "category", "gender", "disability_percent", "special_circumstance",
                "study_mode", "aicte_approved", "notified_premier_institution",
                "other_scholarship", "gap_after_class12", "age_at_admission",
                "recognised_institution", "already_has_pg",
            )
        }
        matched = match_scholarships(empty_profile, records)
        self.assertEqual(len(matched), 147)

    def test_update_in_place_preserves_primary_id_and_user_foreign_keys(self):
        migrate()
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            # Seed a legacy uppercase PM-USP-CSSS row and an unrelated extra row (AICTE-SWANATH-DIPLOMA),
            # plus a user with saved_scholarships, application_tracker, and application_checklist.
            cur = conn.execute(
                """
                INSERT INTO scholarships (
                    scheme_code, name, provider, description,
                    education_levels, eligible_states, eligible_courses,
                    amount, income_limit_text, max_family_income, income_limit_inclusive,
                    application_status, official_application_url, official_source_url,
                    last_verified, eligibility_rules, exceptions, verification_notes, rules_json
                ) VALUES (
                    'PM-USP-CSSS', 'PM-USP Central Sector Scholarship',
                    'Ministry of Education, Government of India', 'Legacy desc',
                    'undergraduate', 'All India', 'Regular UG',
                    'Rs. 12,000', 'Up to 4.5 lakh', 450000, 1,
                    'date_unverified', 'https://scholarships.gov.in/',
                    'https://scholarships.gov.in/All-Scholarships',
                    'Not verified', 'Legacy rules', '', '', '{}'
                )
                """
            )
            original_csss_id = cur.lastrowid

            cur_extra = conn.execute(
                """
                INSERT INTO scholarships (
                    scheme_code, name, provider, description,
                    education_levels, eligible_states, eligible_courses,
                    amount, income_limit_text, max_family_income, income_limit_inclusive,
                    application_status, official_application_url, official_source_url,
                    last_verified, eligibility_rules, exceptions, verification_notes, rules_json
                ) VALUES (
                    'AICTE-SWANATH-DIPLOMA', 'AICTE Swanath Scholarship - Technical Diploma',
                    'AICTE, Government of India', 'Legacy diploma row',
                    'diploma', 'All India', 'AICTE diploma',
                    'Rs. 50,000', 'Up to 8 lakh', 800000, 1,
                    'date_unverified', 'https://scholarships.gov.in/',
                    'https://scholarships.gov.in/All-Scholarships',
                    'Not verified', 'Legacy rules', '', '', '{}'
                )
                """
            )
            extra_id = cur_extra.lastrowid

            user_id = conn.execute(
                "INSERT INTO users (full_name, email, password_hash) VALUES ('Student', 's@example.test', 'hash')"
            ).lastrowid
            conn.execute(
                "INSERT INTO saved_scholarships (user_id, scholarship_id) VALUES (?, ?)",
                (user_id, original_csss_id),
            )
            tracker_id = conn.execute(
                "INSERT INTO application_tracker (user_id, scholarship_id, application_status, notes) VALUES (?, ?, 'preparing', 'Keep me')",
                (user_id, original_csss_id),
            ).lastrowid
            conn.execute(
                "INSERT INTO application_checklist (tracker_id, task_title, is_completed) VALUES (?, 'Income certificate', 1)",
                (tracker_id,),
            )
            conn.commit()
        finally:
            conn.close()

        report = import_catalogue(
            catalogue_path=DEFAULT_CATALOGUE_PATH,
            db_path=self.db_path,
            reference_date=date(2026, 12, 11),
        )
        self.assertIn("pm-usp-csss", report["updated"])
        self.assertEqual(len(report["inserted"]), 150)
        self.assertEqual(len(report["rejected"]), 0)

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            csss_row = conn.execute(
                "SELECT id, scheme_code, rules_json FROM scholarships WHERE LOWER(scheme_code) = 'pm-usp-csss'"
            ).fetchone()
            self.assertIsNotNone(csss_row)
            self.assertEqual(csss_row["id"], original_csss_id)
            self.assertIsInstance(json.loads(csss_row["rules_json"]), list)

            # Extra row not present in JSON must NOT be deleted.
            extra_row = conn.execute(
                "SELECT id FROM scholarships WHERE id = ?", (extra_id,)
            ).fetchone()
            self.assertIsNotNone(extra_row)

            # User, saved, tracker, and checklist rows must remain intact.
            saved_row = conn.execute(
                "SELECT scholarship_id FROM saved_scholarships WHERE user_id = ?", (user_id,)
            ).fetchone()
            self.assertEqual(saved_row["scholarship_id"], original_csss_id)

            tracker_row = conn.execute(
                "SELECT id, notes FROM application_tracker WHERE user_id = ? AND scholarship_id = ?",
                (user_id, original_csss_id),
            ).fetchone()
            self.assertEqual(tracker_row["id"], tracker_id)
            self.assertEqual(tracker_row["notes"], "Keep me")

            checklist_row = conn.execute(
                "SELECT task_title, is_completed FROM application_checklist WHERE tracker_id = ?",
                (tracker_id,),
            ).fetchone()
            self.assertEqual(checklist_row["task_title"], "Income certificate")
            self.assertEqual(checklist_row["is_completed"], 1)
        finally:
            conn.close()

    def test_dry_run_reports_without_mutating_database(self):
        report = import_catalogue(
            catalogue_path=DEFAULT_CATALOGUE_PATH,
            db_path=self.db_path,
            dry_run=True,
            reference_date=date(2026, 12, 11),
        )
        self.assertTrue(report["dry_run"])
        self.assertEqual(len(report["inserted"]), 151)
        self.assertIsNone(report["backup_path"])
        self.assertFalse(self.db_path.exists())

    def test_validation_rejects_duplicates_bad_rules_urls_and_dates(self):
        ref = date(2026, 12, 11)
        bad_records = [
            _sample_valid_record("dup-code"),
            _sample_valid_record("DUP-CODE", name="Another Name"),
            _sample_valid_record(
                "unknown-rule",
                rules=[{"type": "nonexistent_rule_type"}],
            ),
            _sample_valid_record(
                "bad-url",
                official_source_url="http://insecure.example.com/scheme",
            ),
            _sample_valid_record(
                "bad-date-order",
                application_open_date="2027-02-01",
                application_deadline="2027-01-15",
            ),
            _sample_valid_record(
                "stale-open",
                application_open_date="2026-08-01",
                application_deadline="2026-10-05",
                application_status="open",
            ),
            _sample_valid_record(
                "unverified-promoted-open",
                application_open_date=None,
                application_deadline=None,
                application_status="open",
            ),
        ]
        result = validate_catalogue(bad_records, reference_date=ref)
        self.assertEqual(len(result["valid_records"]), 1)
        self.assertEqual(result["valid_records"][0]["scheme_code"], "dup-code")
        rejected_by_code = {item["scheme_code"]: item["errors"] for item in result["rejected_records"]}
        self.assertIn("DUP-CODE", rejected_by_code)
        self.assertIn("unknown-rule", rejected_by_code)
        self.assertIn("bad-url", rejected_by_code)
        self.assertIn("bad-date-order", rejected_by_code)
        self.assertIn("stale-open", rejected_by_code)
        self.assertIn("unverified-promoted-open", rejected_by_code)


if __name__ == "__main__":
    unittest.main()
