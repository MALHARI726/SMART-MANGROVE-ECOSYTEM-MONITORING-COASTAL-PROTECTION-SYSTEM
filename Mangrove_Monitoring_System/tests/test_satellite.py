import tempfile
import unittest
from pathlib import Path

from database.database import get_connection, init_db, reset_demo_data
from modules.vulnerability import compute_vulnerability_score
from satellite.demo_change_detection import (
    ANALYSIS_PERIOD_WINDOWS,
    generate_demo_change_detection_run,
    render_demo_visual_svg,
)


class TestDemoChangeDetectionAndVulnerability(unittest.TestCase):
    def test_generate_demo_change_detection_run_metrics_and_polygons(self):
        res_winter = generate_demo_change_detection_run(2022, 2024, "dry_winter")
        res_pre = generate_demo_change_detection_run(2022, 2024, "pre_monsoon")

        self.assertEqual(res_winter["processingStatus"], "Completed")
        self.assertEqual(res_winter["totalStudyAreaHa"], 12450.0)
        self.assertGreater(res_winter["potentialLossHa"], 0.0)
        self.assertGreater(res_winter["potentialGainHa"], 0.0)
        self.assertGreater(res_winter["investigationHa"], 0.0)
        self.assertGreater(res_winter["areaLostKm2"], res_winter["areaGainedKm2"])
        self.assertLess(res_winter["areaChangePct"], 0.0)
        self.assertEqual(len(res_winter["trendSeries"]), 3)
        self.assertIn("summary", res_winter["insights"])
        self.assertGreater(res_pre["potentialLossHa"], res_winter["potentialLossHa"])

        self.assertEqual(
            round(res_winter["ndviStats"]["current"]["mean"] - res_winter["ndviStats"]["previous"]["mean"], 4),
            res_winter["ndviStats"]["difference"],
        )
        self.assertEqual(
            round(res_winter["ndwiStats"]["current"]["mean"] - res_winter["ndwiStats"]["previous"]["mean"], 4),
            res_winter["ndwiStats"]["difference"],
        )
        self.assertEqual(
            round(res_winter["nbrStats"]["current"]["mean"] - res_winter["nbrStats"]["previous"]["mean"], 4),
            res_winter["nbrStats"]["difference"],
        )

        self.assertEqual(len(res_winter["lossPolygons"]["features"]), 3)
        self.assertEqual(len(res_winter["gainPolygons"]["features"]), 2)
        self.assertEqual(len(res_winter["investigationPolygons"]["features"]), 1)
        self.assertEqual(len(ANALYSIS_PERIOD_WINDOWS), 4)

    def test_render_demo_visual_svg_variants(self):
        for variant in ("prev_rgb.svg", "curr_rgb.svg", "ndvi.svg", "ndwi.svg", "nbr.svg", "change.svg"):
            svg = render_demo_visual_svg(variant, 2022, 2024, "dry_winter")
            self.assertIn("<svg", svg)
            self.assertIn("</svg>", svg)
            self.assertGreater(len(svg), 200)

    def test_vulnerability_risk_explanation(self):
        result = compute_vulnerability_score(
            [
                {
                    "key": "mangrove_loss",
                    "label": "Mangrove Loss Rate",
                    "raw_value": 4.2,
                    "min_expected": 0,
                    "max_expected": 5,
                    "weight": 35,
                    "unit": "%/yr",
                    "description": "Canopy loss rate",
                    "source": "Demo",
                },
                {
                    "key": "coastal_erosion",
                    "label": "Coastal Erosion Index",
                    "raw_value": 78,
                    "min_expected": 0,
                    "max_expected": 100,
                    "weight": 25,
                    "unit": "index",
                    "description": "Shoreline erosion",
                    "source": "Demo",
                },
                {
                    "key": "land_use",
                    "label": "Urban Pressure",
                    "raw_value": 80,
                    "min_expected": 0,
                    "max_expected": 100,
                    "weight": 25,
                    "unit": "index",
                    "description": "Encroachment",
                    "source": "Demo",
                },
                {
                    "key": "water_quality",
                    "label": "Water Quality Stress",
                    "raw_value": 65,
                    "min_expected": 0,
                    "max_expected": 100,
                    "weight": 15,
                    "unit": "index",
                    "description": "Effluent load",
                    "source": "Demo",
                },
            ]
        )
        self.assertEqual(result["category"], "High")
        self.assertIn("Classified as High", result["confidence_note"])
        self.assertIn("High Risk (67–100)", result["confidence_note"])
        self.assertIn("Primary drivers:", result["confidence_note"])


class TestDatabaseMigrationAndStaticSchema(unittest.TestCase):
    def test_database_seeds_demo_change_detection_and_explanations(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "schema_test.db"
            init_db(db_path)
            conn = get_connection(db_path)
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(satellite_analyses)").fetchall()}
            for expected in (
                "previous_year",
                "current_year",
                "ndvi_stats_json",
                "ndwi_stats_json",
                "nbr_stats_json",
                "potential_loss_ha",
                "potential_gain_ha",
                "investigation_ha",
                "analysed_area_ha",
                "has_reference_dataset",
                "classification_scope",
                "processing_status",
                "raster_paths_json",
                "bounds_json",
            ):
                self.assertIn(expected, cols)

            seeded_cd = conn.execute(
                "SELECT COUNT(*) AS c FROM satellite_analyses WHERE data_mode = 'LIVE'"
            ).fetchone()["c"]
            self.assertEqual(seeded_cd, 3)

            vuln_rows = conn.execute("SELECT confidence_note FROM vulnerability_assessments").fetchall()
            self.assertGreaterEqual(len(vuln_rows), 4)
            for row in vuln_rows:
                self.assertIn("Classified as", row["confidence_note"])
                self.assertIn("Primary drivers:", row["confidence_note"])
            conn.close()

            reset_demo_data(db_path)
            conn2 = get_connection(db_path)
            after_reset = conn2.execute(
                "SELECT COUNT(*) AS c FROM satellite_analyses WHERE data_mode = 'LIVE'"
            ).fetchone()["c"]
            self.assertEqual(after_reset, 3)
            conn2.close()


if __name__ == "__main__":
    unittest.main()
