"""Regression tests for Global Catalogue Correction & Integration Repair:
- Lossless JSON <-> CSV round-trip preserving all fields, grading scales, exclusions, and multi-source provenance
- Malformed CSV JSON column detection
- Global currency metadata parity across backend and API
- High-risk archived programmes (Vanier, Banting, Finland aggregate, NORHED II) excluded from active discovery & assistant
- Australia Awards country/residence restriction enforcement
- Truthful impact metrics separating HTTPS source links from independently verified records
- Admin archive preservation across repeated canonical imports
"""

import csv
import io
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
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_corr_roundtrip.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-corr-roundtrip-secret")

import app as scholargo_app
from countries_data import CURRENCIES, normalize_currency_code
from create_admin import create_or_promote_admin
from db import get_db_connection
from import_catalogue import (
    DEFAULT_CATALOGUE_PATH,
    export_catalogue_csv,
    import_catalogue,
    load_records_from_csv,
    validate_catalogue,
)
from repository import list_scholarships
from update_database import migrate


class GlobalCatalogueCorrectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-corr-roundtrip-secret")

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
        self.client = scholargo_app.app.test_client()

    def tearDown(self):
        scholargo_app.rate_limiter.reset()

    def test_lossless_json_csv_json_roundtrip_and_malformed_csv_detection(self):
        canonical = json.loads(DEFAULT_CATALOGUE_PATH.read_text(encoding="utf-8"))
        expected_sources_total = sum(len(r.get("sources") or []) for r in canonical)
        self.assertEqual(expected_sources_total, 160)

        csv_text = export_catalogue_csv(canonical)
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_file = Path(tmpdir) / "roundtrip.csv"
            csv_file.write_text(csv_text, encoding="utf-8")
            reloaded = load_records_from_csv(csv_file)

            self.assertEqual(len(reloaded), len(canonical))
            self.assertEqual(sum(len(r.get("sources") or []) for r in reloaded), expected_sources_total)

            val = validate_catalogue(reloaded)
            self.assertEqual(val["rejected_records"], [])

            by_code_orig = {r["scheme_code"]: r for r in canonical}
            by_code_rt = {r["scheme_code"]: r for r in reloaded}

            compare_fields = (
                "name", "provider", "provider_country", "provider_type",
                "education_levels", "eligible_states", "eligible_courses", "study_modes",
                "amount", "award_amount_min", "award_amount_max", "award_currency", "award_period",
                "funding_type", "tuition_coverage", "living_allowance", "travel_allowance", "other_benefits",
                "min_age", "max_age", "income_limit_text", "max_family_income", "income_limit_inclusive",
                "financial_currency", "financial_period", "academic_grading_scale",
                "application_open_date", "application_deadline", "deadline_time", "deadline_timezone",
                "academic_cycle", "application_status", "record_status", "verification_level", "is_archived",
                "citizenship_scope", "residence_scope", "destination_scope",
                "eligible_citizenships", "excluded_citizenships",
                "eligible_residences", "excluded_residences", "study_destinations",
                "official_application_url", "official_source_url", "last_verified",
                "eligibility_rules", "exceptions", "verification_notes", "rules", "sources",
            )
            for code, orig in by_code_orig.items():
                rt = by_code_rt[code]
                for field in compare_fields:
                    self.assertEqual(rt.get(field), orig.get(field), f"Mismatch on {code}.{field}")

            # Verify DB parity between JSON import and CSV import
            db_json = Path(tmpdir) / "from_json.db"
            db_csv = Path(tmpdir) / "from_csv.db"
            import_catalogue(catalogue_path=DEFAULT_CATALOGUE_PATH, db_path=db_json, create_backup=False)
            import_catalogue(catalogue_path=csv_file, db_path=db_csv, create_backup=False)

            c1 = sqlite3.connect(db_json)
            c2 = sqlite3.connect(db_csv)
            try:
                self.assertEqual(
                    c1.execute("SELECT COUNT(*) FROM scholarship_sources").fetchone()[0],
                    c2.execute("SELECT COUNT(*) FROM scholarship_sources").fetchone()[0],
                )
                self.assertEqual(
                    c1.execute("SELECT COUNT(*) FROM scholarships WHERE is_archived = 1").fetchone()[0],
                    c2.execute("SELECT COUNT(*) FROM scholarships WHERE is_archived = 1").fetchone()[0],
                )
            finally:
                c1.close()
                c2.close()

            # Malformed sources_json raises a clear ValueError referencing row and scheme_code
            reader = csv.DictReader(io.StringIO(csv_text))
            fieldnames = reader.fieldnames
            rows = list(reader)
            for row in rows:
                if row["scheme_code"] == "fulbright-foreign-student-us":
                    row["sources_json"] = "{malformed_json"
                    break
            bad_buf = io.StringIO()
            writer = csv.DictWriter(bad_buf, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

            bad_csv = Path(tmpdir) / "bad.csv"
            bad_csv.write_text(bad_buf.getvalue(), encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                load_records_from_csv(bad_csv)
            self.assertIn("fulbright-foreign-student-us", str(ctx.exception))

    def test_all_catalogue_currencies_supported_in_backend_and_countries_endpoint(self):
        canonical = json.loads(DEFAULT_CATALOGUE_PATH.read_text(encoding="utf-8"))
        used_currencies = set()
        for r in canonical:
            if r.get("award_currency"):
                used_currencies.add(r["award_currency"])
            if r.get("financial_currency"):
                used_currencies.add(r["financial_currency"])

        for cur in used_currencies:
            self.assertIn(cur, CURRENCIES, f"Currency {cur} missing from CURRENCIES")
            self.assertEqual(normalize_currency_code(cur), cur)

        # Invalid codes rejected
        self.assertIsNone(normalize_currency_code("XYZ"))
        self.assertIsNone(normalize_currency_code("US"))
        self.assertIsNone(normalize_currency_code(""))

        api_meta = self.client.get("/api/countries").get_json()
        api_codes = {c["code"] for c in api_meta["currencies"]}
        self.assertTrue(used_currencies.issubset(api_codes))

    def test_archived_high_risk_programmes_excluded_and_australia_awards_country_restricted(self):
        archived_codes = {
            "vanier-canada-graduate-scholarships",
            "banting-postdoctoral-fellowships-ca",
            "finland-scholarship-programme",
            "norway-norhed-partnership-grants",
        }
        active_list = list_scholarships()
        active_codes = {s["scheme_code"] for s in active_list}
        for ac in archived_codes:
            self.assertNotIn(ac, active_codes)

        # Assistant must not recommend archived programmes
        asst_ca = self.client.post(
            "/api/assistant",
            json={"message": "I am not an Indian citizen. Citizenship Kenya, study in Canada, postgraduate."},
        ).get_json()
        rec_codes = {r["scheme_code"] for r in asst_ca["recommendations"]}
        self.assertFalse(rec_codes.intersection(archived_codes))

        # Australia Awards: eligible for Fiji/Indonesia resident & citizen, rejected for US/DE citizens
        aa_fiji = self.client.get(
            "/api/scholarships?search=Australia%20Awards%20Scholarships&education=postgraduate&citizenship=FJ&residence=FJ&destination=AU&age_at_admission=25"
        ).get_json()
        self.assertEqual(aa_fiji["count"], 1)
        self.assertIn(aa_fiji["scholarships"][0]["match_status"], ("likely_match", "potential_match"))

        aa_us = self.client.get(
            "/api/scholarships?search=Australia%20Awards%20Scholarships&education=postgraduate&citizenship=US&residence=US&destination=AU&age_at_admission=25"
        ).get_json()
        self.assertEqual(aa_us["count"], 1)
        self.assertEqual(aa_us["scholarships"][0]["match_status"], "not_eligible")

    def test_truthful_impact_metrics_and_admin_archive_persistence_across_reimport(self):
        create_or_promote_admin(email="admin-corr@example.com", full_name="Corr Admin", password="admin-password-12345")
        self.client.post("/api/login", json={"email": "admin-corr@example.com", "password": "admin-password-12345"})

        unver_payload = {
            "scheme_code": "TEST-UNVER-HTTPS",
            "name": "Unverified HTTPS Test Award",
            "provider": "Example Foundation",
            "provider_country": "US",
            "provider_type": "private_foundation",
            "description": "Test scheme with HTTPS URL but placeholder last_verified.",
            "education_levels": ["postgraduate"],
            "eligible_states": ["International"],
            "eligible_courses": "All",
            "amount": "Varies",
            "award_currency": "USD",
            "income_limit_text": "None",
            "application_status": "date_unverified",
            "record_status": "date_unverified",
            "verification_level": "date_unverified",
            "official_application_url": "https://example.org/apply",
            "official_source_url": "https://example.org/source",
            "last_verified": "Not independently verified",
            "eligibility_rules": "Open to postgraduate applicants.",
            "verification_notes": "Placeholder unverified entry.",
            "rules": [{"type": "education_level", "levels": ["postgraduate"]}],
        }
        r1 = self.client.post("/api/admin/scholarships", json=unver_payload)
        self.assertEqual(r1.status_code, 201)

        iso_unver_payload = dict(unver_payload)
        iso_unver_payload["scheme_code"] = "TEST-ISO-DATE-UNVER"
        iso_unver_payload["name"] = "ISO Date But Unverified Level Award"
        iso_unver_payload["last_verified"] = "2026-12-15"
        r2 = self.client.post("/api/admin/scholarships", json=iso_unver_payload)
        self.assertEqual(r2.status_code, 201)

        ver_payload = dict(unver_payload)
        ver_payload["scheme_code"] = "TEST-OFFICIALLY-VERIFIED"
        ver_payload["name"] = "Officially Verified Open Test Award"
        ver_payload["application_status"] = "open"
        ver_payload["record_status"] = "verified_open"
        ver_payload["verification_level"] = "officially_verified"
        ver_payload["application_deadline"] = "2027-06-30"
        ver_payload["last_verified"] = "2026-12-15"
        ver_payload["verification_notes"] = "Verified directly against official provider call for 2027."
        r3 = self.client.post("/api/admin/scholarships", json=ver_payload)
        self.assertEqual(r3.status_code, 201)
        ver_id = r3.get_json()["scholarship"]["id"]

        imp = self.client.get("/api/impact").get_json()["metrics"]
        self.assertEqual(imp["catalogue_scholarships_active"], 150)
        self.assertEqual(imp["catalogue_scholarships_with_source_refs"], 150)
        self.assertEqual(imp["catalogue_scholarships_independently_verified"], 3)
        self.assertEqual(imp["catalogue_scholarships_verified_active_dates"], 1)
        self.assertEqual(imp["catalogue_scholarships_archived"], 4)

        self.assertEqual(self.client.post(f"/api/admin/scholarships/{ver_id}/archive").status_code, 200)
        imp_after_arch = self.client.get("/api/impact").get_json()["metrics"]
        self.assertEqual(imp_after_arch["catalogue_scholarships_active"], 149)
        self.assertEqual(imp_after_arch["catalogue_scholarships_verified_active_dates"], 0)
        self.assertEqual(imp_after_arch["catalogue_scholarships_archived"], 5)

        conn = get_db_connection()
        try:
            fulbright_id = conn.execute(
                "SELECT id FROM scholarships WHERE scheme_code = 'fulbright-foreign-student-us'"
            ).fetchone()["id"]
        finally:
            conn.close()
        self.assertEqual(self.client.post(f"/api/admin/scholarships/{fulbright_id}/archive").status_code, 200)
        import_catalogue(
            catalogue_path=DEFAULT_CATALOGUE_PATH,
            db_path=Path(os.environ["SCHOLARGO_DATABASE"]),
            dry_run=False,
            create_backup=False,
        )
        conn = get_db_connection()
        try:
            row = conn.execute(
                "SELECT is_archived, record_status FROM scholarships WHERE id = ?",
                (fulbright_id,),
            ).fetchone()
            self.assertEqual(row["is_archived"], 1)
            self.assertEqual(row["record_status"], "archived")
        finally:
            conn.close()



    def test_mext_fulbright_and_reach_oxford_citizenship_metadata_and_matching(self):
        from matching import match_scholarships
        canonical = json.loads(DEFAULT_CATALOGUE_PATH.read_text(encoding="utf-8"))
        by_code = {r["scheme_code"]: r for r in canonical}

        expected_specs = {
            "mext-research-students-japan": ("JP", "Asia/Tokyo"),
            "fulbright-foreign-student-us": ("US", "America/New_York"),
            "reach-oxford-scholarships": ("GB", "Europe/London"),
        }
        for code, (host_cc, _) in expected_specs.items():
            rec = by_code[code]
            self.assertEqual(rec["citizenship_scope"], "specific")
            self.assertEqual(rec["eligible_citizenships"], [])
            self.assertIn(host_cc, rec["excluded_citizenships"])
            cit_rules = [r for r in rec["rules"] if r.get("type") == "citizenship_in"]
            self.assertEqual(len(cit_rules), 1)
            self.assertEqual(cit_rules[0]["scope"], "specific")
            self.assertEqual(cit_rules[0]["countries"], [])
            self.assertIn(host_cc, cit_rules[0]["excluded"])
            self.assertTrue(any(r.get("type") == "manual" for r in rec["rules"]))

        # Test MEXT Research matching outcomes:
        mext_db = [s for s in list_scholarships(search="MEXT") if s["scheme_code"] == "mext-research-students-japan"][0]
        # 1) Excluded host-country applicant (JP) -> not_eligible
        mext_jp = match_scholarships(
            {"education_level": "postgraduate", "citizenship_countries": ["JP"], "destination_countries": ["JP"]},
            [mext_db],
        )[0]
        self.assertEqual(mext_jp["result_code"], "not_eligible")

        # 2) Non-host-country applicant (IN) with unknown country list -> potential_match (manual review, not globally eligible or rejected)
        mext_in = match_scholarships(
            {"education_level": "postgraduate", "citizenship_countries": ["IN"], "destination_countries": ["JP"]},
            [mext_db],
        )[0]
        self.assertEqual(mext_in["result_code"], "potential_match")
        self.assertEqual(mext_in["criteria_not_satisfied"], [])
        self.assertTrue(len(mext_in["manual_verification"]) >= 1)

        # 3) Missing citizenship profile -> more_information_required
        mext_missing = match_scholarships(
            {"education_level": "postgraduate", "destination_countries": ["JP"]},
            [mext_db],
        )[0]
        self.assertEqual(mext_missing["result_code"], "more_information_required")

        # Test Fulbright matching outcomes:
        fb_db = [s for s in list_scholarships(search="Fulbright Foreign Student") if s["scheme_code"] == "fulbright-foreign-student-us"][0]
        fb_us = match_scholarships(
            {"education_level": "postgraduate", "citizenship_countries": ["US"], "destination_countries": ["US"]},
            [fb_db],
        )[0]
        self.assertEqual(fb_us["result_code"], "not_eligible")

        fb_ke = match_scholarships(
            {"education_level": "postgraduate", "citizenship_countries": ["KE"], "destination_countries": ["US"]},
            [fb_db],
        )[0]
        self.assertEqual(fb_ke["result_code"], "potential_match")
        self.assertEqual(fb_ke["criteria_not_satisfied"], [])

        fb_missing = match_scholarships(
            {"education_level": "postgraduate", "destination_countries": ["US"]},
            [fb_db],
        )[0]
        self.assertEqual(fb_missing["result_code"], "more_information_required")

    def test_frontend_date_labels_and_impact_metrics_parity(self):
        from import_catalogue import _summarize_records
        canonical = json.loads(DEFAULT_CATALOGUE_PATH.read_text(encoding="utf-8"))
        summary = _summarize_records(canonical)

        imp = self.client.get("/api/impact").get_json()["metrics"]
        self.assertEqual(imp["confirmed_cross_border_scholarships"], summary["confirmed_cross_border_scholarships"])
        self.assertEqual(imp["manual_country_verification_scholarships"], summary["manual_country_verification_scholarships"])
        self.assertEqual(imp["catalogue_scholarships_recorded_review_metadata"], summary["recorded_source_date_review_records"])
        self.assertEqual(imp["catalogue_scholarships_with_source_refs"], summary["records_with_https_sources"])

        # Verify student-facing JS files use truthful check-date wording rather than 'Last Verified:'
        for js_name in ("app.js", "assistant.js", "compare.js", "deadlines.js", "discover.js"):
            js_txt = (PROJECT_ROOT / "frontend" / "js" / js_name).read_text(encoding="utf-8")
            self.assertNotIn("Last Verified:", js_txt)
            self.assertNotIn("Source Verified:", js_txt)
            self.assertIn("Information last checked:", js_txt)
            self.assertIn("Information check date not recorded", js_txt)

        impact_html = (PROJECT_ROOT / "frontend" / "pages" / "impact.html").read_text(encoding="utf-8")
        self.assertNotIn("Independently Verified Records", impact_html)
        self.assertIn("Records with Recorded Source/Date Checks", impact_html)
        self.assertIn("Confirmed Cross-Border Eligibility", impact_html)
        self.assertIn("Manual Country Verification Required", impact_html)


if __name__ == "__main__":
    unittest.main()
