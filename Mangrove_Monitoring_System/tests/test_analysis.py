import tempfile
import unittest
from pathlib import Path

from modules.alerts import evaluate_alert_severity
from modules.field_reporting import (
    resolve_safe_upload_path,
    save_validated_upload,
    validate_field_report_input,
)
from modules.vulnerability import compute_vulnerability_score


class TestAnalysisModules(unittest.TestCase):
    def test_vulnerability_missing_indicators_not_zero(self):
        res = compute_vulnerability_score(
            [
                {"key": "loss", "label": "Loss", "raw_value": 4.0, "min_expected": 0, "max_expected": 5, "weight": 50},
                {"key": "erosion", "label": "Erosion", "raw_value": 60, "min_expected": 0, "max_expected": 100, "weight": 30},
                {"key": "water", "label": "Water", "raw_value": None, "min_expected": 0, "max_expected": 100, "weight": 20},
            ]
        )
        self.assertTrue(res["sufficient_data"])
        self.assertEqual(res["data_completeness_pct"], 80.0)
        self.assertEqual(len(res["excluded_indicators"]), 1)
        self.assertEqual(res["category"], "High")

    def test_vulnerability_insufficient_data(self):
        res = compute_vulnerability_score(
            [
                {"key": "loss", "label": "Loss", "raw_value": None, "min_expected": 0, "max_expected": 5, "weight": 60},
                {"key": "water", "label": "Water", "raw_value": 40, "min_expected": 0, "max_expected": 100, "weight": 40},
            ]
        )
        self.assertFalse(res["sufficient_data"])
        self.assertIsNone(res["score"])
        self.assertEqual(res["category"], "Insufficient Data")

    def test_alert_severity_thresholds(self):
        self.assertEqual(evaluate_alert_severity(3.5, 40.0), "High")
        self.assertEqual(evaluate_alert_severity(1.0, 72.0), "High")
        self.assertEqual(evaluate_alert_severity(1.8, 30.0), "Medium")
        self.assertEqual(evaluate_alert_severity(0.2, 20.0), None)

    def test_field_report_validation_and_upload_safety(self):
        ok, _ = validate_field_report_input(
            "Sector 7 · Airoli Creek", 19.15, 72.98, "Coastal damage", "Bank erosion observed along southern channel."
        )
        self.assertTrue(ok)

        ok_bad, _ = validate_field_report_input("A", 19.15, 72.98, "Coastal damage", "Too short")
        self.assertFalse(ok_bad)

        with tempfile.TemporaryDirectory() as tmp:
            up_dir = Path(tmp)
            valid, fname, _ = save_validated_upload(b"\xff\xd8\xff\xe0test", "photo.jpg", "image/jpeg", up_dir)
            self.assertTrue(valid)
            self.assertIsNotNone(resolve_safe_upload_path(fname, up_dir))

            bad_file, _, _ = save_validated_upload(b"<svg/>", "evil.svg", "image/svg+xml", up_dir)
            self.assertFalse(bad_file)
            self.assertIsNone(resolve_safe_upload_path("../../etc/passwd", up_dir))


if __name__ == "__main__":
    unittest.main()
