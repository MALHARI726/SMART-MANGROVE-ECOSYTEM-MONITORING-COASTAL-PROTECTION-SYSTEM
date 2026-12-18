import importlib.util
import tempfile
import unittest
from pathlib import Path

HAS_FLASK = importlib.util.find_spec("flask") is not None


@unittest.skipUnless(HAS_FLASK, "Flask package is not installed in this environment")
class TestFlaskAppRoutes(unittest.TestCase):
    def setUp(self):
        from app import create_app

        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": Path(self.tmp.name) / "app_test.db",
                "UPLOAD_FOLDER": Path(self.tmp.name) / "uploads",
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def test_pages_and_dashboard_api(self):
        for route in ("/", "/dashboard", "/change-detection", "/vulnerability", "/alerts"):
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200)

        removed = self.client.get("/field-reporting")
        self.assertEqual(removed.status_code, 404)

        dash = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dash["studyArea"]["name"], "Thane Creek")
        self.assertIsNotNone(dash["latestSatelliteChange"])
        self.assertTrue(len(dash["satelliteHistory"]) >= 2)
        for z in dash["vulnerabilityZones"]:
            self.assertIn("Classified as", z["confidenceNote"])
            self.assertIn("Primary drivers:", z["confidenceNote"])

    def test_demo_change_detection_endpoints_and_svg(self):
        cd_get = self.client.get("/api/change-detection")
        self.assertEqual(cd_get.status_code, 200)
        payload = cd_get.get_json()
        self.assertEqual(payload["studyArea"]["id"], "thane-creek")
        self.assertTrue(payload["demoMode"])
        self.assertTrue(payload["credentialsConfigured"])
        self.assertTrue(len(payload["periods"]) >= 4)
        self.assertIsNotNone(payload["latest"])
        self.assertIn("areaLostKm2", payload["latest"])
        self.assertIn("trendSeries", payload["latest"])
        self.assertTrue(len(payload["history"]) >= 3)

        cd_run = self.client.post(
            "/api/change-detection/run",
            json={"previousYear": 2021, "currentYear": 2024, "analysisPeriod": "post_monsoon"},
        )
        self.assertEqual(cd_run.status_code, 201)
        run_body = cd_run.get_json()
        self.assertTrue(run_body["ok"])
        self.assertGreater(run_body["analysis"]["potentialLossHa"], 0)
        self.assertTrue(len(run_body["analysis"]["investigationPolygons"]["features"]) > 0)

        svg_res = self.client.get("/api/change-detection/visual/change.svg?prev=2022&curr=2024&period=dry_winter")
        self.assertEqual(svg_res.status_code, 200)
        self.assertIn("image/svg+xml", svg_res.content_type)
        self.assertIn(b"<svg", svg_res.data)

    def test_change_detection_year_validation(self):
        bad_years = self.client.post(
            "/api/change-detection/run",
            json={"previousYear": 2024, "currentYear": 2022, "analysisPeriod": "dry_winter"},
        )
        self.assertEqual(bad_years.status_code, 400)


if __name__ == "__main__":
    unittest.main()
