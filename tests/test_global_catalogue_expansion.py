"""Phase 5 & Phase 6 tests: Global 150-record catalogue, FK-safe rebuild, CSV/JSON import & rollback,
international filters/pagination, age/grading/currency rules, AI assistant integration, and security checks.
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
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_global_cat_exp.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-global-cat-secret-key")

import app as scholargo_app
from countries_data import PROVIDER_TYPES
from create_admin import create_or_promote_admin
from db import get_db_connection
from import_catalogue import (
    DEFAULT_CATALOGUE_PATH,
    import_catalogue,
    rollback_database,
    validate_catalogue,
)
from matching import match_scholarships
from repository import list_scholarships
from update_database import migrate


class GlobalCatalogueExpansionAndSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-global-cat-secret-key")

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
            catalogue_path=DEFAULT_CATALOGUE_PATH,
            db_path=Path(os.environ["SCHOLARGO_DATABASE"]),
            dry_run=False,
            create_backup=False,
        )
        self.assertEqual(report["rejected"], [])
        self.assertEqual(len(report["inserted"]), 151)
        self.client = scholargo_app.app.test_client()

    def tearDown(self):
        scholargo_app.rate_limiter.reset()

    def test_phase0_table_rebuild_preserves_all_child_foreign_keys(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            legacy_db = Path(tmpdir) / "pre_provider_rebuild.db"
            conn = sqlite3.connect(legacy_db)
            conn.executescript(
                """
                PRAGMA foreign_keys = ON;
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'student',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE scholarships (
                    id INTEGER PRIMARY KEY,
                    scheme_code TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    provider_country TEXT NOT NULL DEFAULT 'IN',
                    provider_type TEXT NOT NULL DEFAULT 'government',
                    description TEXT NOT NULL,
                    education_levels TEXT NOT NULL,
                    eligible_states TEXT NOT NULL,
                    eligible_courses TEXT NOT NULL,
                    amount TEXT NOT NULL,
                    income_limit_text TEXT NOT NULL,
                    application_status TEXT NOT NULL DEFAULT 'date_unverified',
                    official_application_url TEXT NOT NULL,
                    official_source_url TEXT NOT NULL,
                    last_verified TEXT NOT NULL,
                    eligibility_rules TEXT NOT NULL,
                    exceptions TEXT NOT NULL DEFAULT '',
                    verification_notes TEXT NOT NULL DEFAULT '',
                    rules_json TEXT NOT NULL,
                    is_archived INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    CHECK (provider_type IN ('government', 'university', 'foundation', 'international_org', 'other'))
                );
                CREATE TABLE saved_scholarships (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    scholarship_id INTEGER NOT NULL,
                    saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (scholarship_id) REFERENCES scholarships(id) ON DELETE CASCADE
                );
                CREATE TABLE application_tracker (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    scholarship_id INTEGER NOT NULL,
                    application_status TEXT NOT NULL DEFAULT 'interested',
                    notes TEXT DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (scholarship_id) REFERENCES scholarships(id) ON DELETE CASCADE
                );
                INSERT INTO users (id, full_name, email, password_hash) VALUES (7, 'FK Student', 'fk@example.com', 'hash');
                INSERT INTO scholarships (
                    id, scheme_code, name, provider, description, education_levels, eligible_states,
                    eligible_courses, amount, income_limit_text, application_status,
                    official_application_url, official_source_url, last_verified, eligibility_rules, rules_json
                ) VALUES (
                    42, 'FK-KEEP-ME', 'Preserved Scheme', 'Test Org', 'Desc', '["undergraduate"]', '["All India"]',
                    'All', 'Rs. 10,000', 'None', 'date_unverified',
                    'https://example.org/apply', 'https://example.org/src', '2026-12-01', 'Rules', '[{"type":"indian_citizen"}]'
                );
                INSERT INTO saved_scholarships (user_id, scholarship_id) VALUES (7, 42);
                INSERT INTO application_tracker (user_id, scholarship_id, application_status) VALUES (7, 42, 'submitted');
                """
            )
            conn.commit()
            conn.close()

            orig_env = os.environ.get("SCHOLARGO_DATABASE")
            os.environ["SCHOLARGO_DATABASE"] = str(legacy_db)
            try:
                migrate(create_backup=True)
            finally:
                if orig_env is None:
                    os.environ.pop("SCHOLARGO_DATABASE", None)
                else:
                    os.environ["SCHOLARGO_DATABASE"] = orig_env

            check = sqlite3.connect(legacy_db)
            try:
                self.assertEqual(check.execute("SELECT id FROM scholarships WHERE scheme_code = 'FK-KEEP-ME'").fetchone()[0], 42)
                self.assertEqual(check.execute("SELECT COUNT(*) FROM saved_scholarships WHERE user_id = 7 AND scholarship_id = 42").fetchone()[0], 1)
                self.assertEqual(check.execute("SELECT COUNT(*) FROM application_tracker WHERE user_id = 7 AND scholarship_id = 42").fetchone()[0], 1)
                self.assertEqual(check.execute("PRAGMA foreign_key_check").fetchall(), [])
            finally:
                check.close()

    def test_global_catalogue_coverage_csv_import_and_rollback(self):
        raw_records = json.loads(DEFAULT_CATALOGUE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len(raw_records), 151)
        val = validate_catalogue(raw_records)
        self.assertEqual(val["rejected_records"], [])

        for cat in (
            "national_government",
            "state_provincial_government",
            "government_ministry",
            "public_university",
            "private_university",
            "private_foundation",
            "corporate_programme",
            "nonprofit",
            "international_org",
            "research_institution",
            "charitable_trust",
            "other",
        ):
            self.assertIn(cat, PROVIDER_TYPES)

        impact = self.client.get("/api/impact").get_json()
        regions = impact["scholarships_by_region"]
        for reg in ("Asia", "Europe", "Americas", "Oceania", "Africa"):
            self.assertGreater(regions.get(reg, 0), 0, f"Expected records in {reg}")
        self.assertGreaterEqual(len(impact["metrics"]["currencies_represented"]), 25)
        from import_catalogue import _summarize_records
        expected_sum = _summarize_records(raw_records)
        self.assertEqual(impact["metrics"]["confirmed_cross_border_scholarships"], expected_sum["confirmed_cross_border_scholarships"])
        self.assertEqual(impact["metrics"]["confirmed_cross_border_scholarships"], 89)
        self.assertEqual(impact["metrics"]["manual_country_verification_scholarships"], expected_sum["manual_country_verification_scholarships"])
        self.assertEqual(impact["metrics"]["manual_country_verification_scholarships"], 38)
        self.assertEqual(impact["metrics"]["catalogue_scholarships_recorded_review_metadata"], expected_sum["recorded_source_date_review_records"])
        self.assertEqual(impact["metrics"]["catalogue_scholarships_recorded_review_metadata"], 2)

        csv_path = PROJECT_ROOT / "backend" / "data" / "scholarships.csv"
        self.assertTrue(csv_path.exists())
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_db = Path(tmpdir) / "csv_import.db"
            rep1 = import_catalogue(catalogue_path=csv_path, db_path=csv_db, create_backup=False)
            self.assertEqual(rep1["rejected"], [])
            self.assertEqual(len(rep1["inserted"]), 151)

            rep2 = import_catalogue(catalogue_path=csv_path, db_path=csv_db, create_backup=True)
            self.assertEqual(len(rep2["unchanged"]), 151)
            self.assertIsNotNone(rep2["backup_path"])

            mut_conn = sqlite3.connect(csv_db)
            mut_conn.execute("DELETE FROM scholarships")
            mut_conn.commit()
            mut_conn.close()

            rollback_database(rep2["backup_path"], db_path=csv_db)
            restored_conn = sqlite3.connect(csv_db)
            try:
                self.assertEqual(restored_conn.execute("SELECT COUNT(*) FROM scholarships").fetchone()[0], 151)
            finally:
                restored_conn.close()

    def test_discovery_global_filters_sorting_pagination_and_age_matching(self):
        eu_p1 = self.client.get("/api/scholarships?region=Europe&per_page=5&page=1&sort=name").get_json()
        self.assertEqual(eu_p1["status"], "success")
        self.assertEqual(eu_p1["per_page"], 5)
        self.assertEqual(eu_p1["page"], 1)
        self.assertGreater(eu_p1["total_matched"], 10)
        self.assertGreater(eu_p1["total_pages"], 2)
        self.assertEqual(len(eu_p1["scholarships"]), 5)
        for sch in eu_p1["scholarships"]:
            self.assertEqual(sch["provider_region"], "Europe")

        eu_p2 = self.client.get("/api/scholarships?region=Europe&per_page=5&page=2&sort=name").get_json()
        self.assertEqual(eu_p2["page"], 2)
        self.assertNotEqual(eu_p1["scholarships"][0]["scheme_code"], eu_p2["scholarships"][0]["scheme_code"])

        priv = self.client.get("/api/scholarships?provider_sector=private&funding_type=fully_funded").get_json()
        self.assertGreater(priv["total_matched"], 0)
        for sch in priv["scholarships"]:
            self.assertEqual(sch["funding_type"], "fully_funded")

        ng_uk = self.client.get(
            "/api/scholarships?education=postgraduate&citizenship=NG&destination=GB&provider_country=GB"
        ).get_json()
        self.assertTrue(ng_uk["is_non_india_student"])
        self.assertGreater(ng_uk["eligible_total_count"], 0)
        self.assertEqual(ng_uk["open_count"], 0)
        self.assertFalse(ng_uk["has_actionable_matches"])

        schwarzman = [s for s in list_scholarships(search="Schwarzman") if s["scheme_code"] == "schwarzman-scholars-tsinghua"][0]
        under_age = match_scholarships(
            {"education_level": "postgraduate", "citizenship_countries": ["IN"], "destination_countries": ["CN"], "age_at_admission": 24},
            [schwarzman],
        )[0]
        self.assertEqual(under_age["result_code"], "potential_match")
        self.assertEqual(under_age["criteria_not_satisfied"], [])

        over_age = match_scholarships(
            {"education_level": "postgraduate", "citizenship_countries": ["IN"], "destination_countries": ["CN"], "age_at_admission": 32},
            [schwarzman],
        )[0]
        self.assertEqual(over_age["result_code"], "not_eligible")

        asst = self.client.post(
            "/api/assistant",
            json={"message": "I am not an Indian citizen. Citizenship Kenya, study in Germany, postgraduate."},
        ).get_json()
        self.assertTrue(asst["is_non_india_student"])
        self.assertEqual(asst["profile_detected"]["destination_countries"], ["DE"])
        self.assertGreater(asst["eligible_total_count"], 0)
        self.assertFalse(asst["has_actionable_matches"])
        self.assertGreater(len(asst["recommendations"]), 0)

    def test_phase6_admin_validation_report_and_sql_injection_protection(self):
        sqli = self.client.get("/api/scholarships?search=' OR 1=1 --&region=Asia")
        self.assertEqual(sqli.status_code, 200)
        self.assertEqual(sqli.get_json()["count"], 0)

        self.assertEqual(self.client.get("/api/scholarships?region=Atlantis").status_code, 400)
        self.assertEqual(self.client.get("/api/scholarships?provider_sector=unknown").status_code, 400)

        self.assertEqual(self.client.get("/api/admin/catalogue-validation").status_code, 401)
        create_or_promote_admin(email="admin-glob@example.com", full_name="Global Admin", password="admin-password-12345")
        self.client.post("/api/login", json={"email": "admin-glob@example.com", "password": "admin-password-12345"})

        val_rep = self.client.get("/api/admin/catalogue-validation")
        self.assertEqual(val_rep.status_code, 200)
        vdata = val_rep.get_json()
        self.assertEqual(vdata["total_active"], 147)
        self.assertEqual(vdata["duplicate_name_warnings"], [])


if __name__ == "__main__":
    unittest.main()
