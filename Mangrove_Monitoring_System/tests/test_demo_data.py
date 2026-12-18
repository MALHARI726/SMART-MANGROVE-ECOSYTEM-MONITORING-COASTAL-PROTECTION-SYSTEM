import tempfile
import unittest
from pathlib import Path
from database.database import get_connection, init_db, reset_demo_data
from modules.alerts import generate_alerts_from_analysis
from modules.expert_review import record_alert_review
from modules.field_reporting import (
    resolve_safe_upload_path,
    save_validated_upload,
    validate_field_report_input,
)


class TestDemoDatasetAndSecurity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        self.upload_dir = Path(self.tmp.name) / "uploads"
        init_db(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_thane_creek_demo_seeded(self):
        conn = get_connection(self.db_path)
        try:
            areas = conn.execute("SELECT id, name FROM study_areas").fetchall()
            self.assertEqual(len(areas), 1)
            self.assertEqual(areas[0]["id"], "thane-creek")
        finally:
            conn.close()
        reset_demo_data(self.db_path)

    def test_alerts_duplicate_prevention_and_human_review(self):
        conn = get_connection(self.db_path)
        try:
            generate_alerts_from_analysis(conn, "DEMO", "thane-creek")
            second_run = generate_alerts_from_analysis(conn, "DEMO", "thane-creek")
            self.assertEqual(second_run, 0)

            pending = conn.execute(
                "SELECT id FROM alerts WHERE data_mode = 'DEMO' AND review_status = 'Pending' LIMIT 1"
            ).fetchone()
            self.assertIsNotNone(pending)

            ok, _ = record_alert_review(
                conn, pending["id"], "DEMO", "Verified", "Field Ecologist", "Confirmed canopy loss."
            )
            self.assertTrue(ok)
        finally:
            conn.close()

    def test_upload_validation_and_path_traversal(self):
        ok, _ = validate_field_report_input("Sector 7", 19.15, 72.97, "Illegal dumping", "Debris near creek culvert.")
        self.assertTrue(ok)

        bad_ext, _, _ = save_validated_upload(b"<svg></svg>", "bad.svg", "image/svg+xml", self.upload_dir)
        self.assertFalse(bad_ext)

        good, name, _ = save_validated_upload(b"\xff\xd8\xff\xe0", "photo.jpg", "image/jpeg", self.upload_dir)
        self.assertTrue(good)
        self.assertIsNotNone(resolve_safe_upload_path(name, self.upload_dir))
        self.assertIsNone(resolve_safe_upload_path("../../config.py", self.upload_dir))


if __name__ == "__main__":
    unittest.main()
