"""Tests for Hero Quick-Matcher backend filtering (`destination_scope` and handoff params)."""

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
os.environ.setdefault("SCHOLARGO_DATABASE", os.path.join(_TEMP.name, "test_quick_match.db"))
os.environ.setdefault("SCHOLARGO_SECRET_KEY", "test-only-quick-match-key")

import app as scholargo_app
from db import get_db_connection
from import_catalogue import import_catalogue
from update_database import migrate


class HeroQuickMatchApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scholargo_app.app.config.update(TESTING=True, SECRET_KEY="test-only-quick-match-key")
        migrate()
        conn = get_db_connection()
        try:
            conn.execute("DELETE FROM scholarships")
            conn.commit()
        finally:
            conn.close()
        import_catalogue(
            catalogue_path=PROJECT_ROOT / "backend" / "data" / "scholarships.json",
            db_path=Path(os.environ["SCHOLARGO_DATABASE"]),
            dry_run=False,
            create_backup=False,
        )

    def setUp(self):
        scholargo_app.rate_limiter.reset()
        self.client = scholargo_app.app.test_client()

    def test_quick_match_supports_domestic_and_international_scope(self):
        dom = self.client.get("/api/scholarships?citizenship=IN&education=undergraduate&destination_scope=domestic&per_page=3")
        self.assertEqual(dom.status_code, 200)
        dom_json = dom.get_json()
        self.assertGreater(dom_json["eligible_total_count"], 0)
        self.assertLessEqual(len(dom_json["scholarships"]), 3)

        intl = self.client.get("/api/scholarships?citizenship=IN&education=postgraduate&destination_scope=international&per_page=3")
        self.assertEqual(intl.status_code, 200)
        intl_json = intl.get_json()
        self.assertGreater(intl_json["eligible_total_count"], 0)
        self.assertLessEqual(len(intl_json["scholarships"]), 3)

        bad = self.client.get("/api/scholarships?destination_scope=mars")
        self.assertEqual(bad.status_code, 400)


if __name__ == "__main__":
    unittest.main()
