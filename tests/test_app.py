import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend import analysis, samples  # noqa: E402
from backend.app import create_app  # noqa: E402


def types(result):
    return {e["type"] for e in result["events"]}


class AnalysisTests(unittest.TestCase):
    def run_variant(self, name, config=None):
        return analysis.analyse(analysis.load_dataframe(samples.sample_csv(name)), config)

    def test_standard_trip_finds_every_event_type(self):
        result = self.run_variant("standard")
        self.assertEqual(types(result), {"Overspeed", "Harsh acceleration", "Harsh braking", "Prolonged idle"})
        self.assertLess(result["score"], 100)

    def test_smooth_trip_is_clean(self):
        result = self.run_variant("smooth")
        self.assertEqual(result["events"], [])
        self.assertEqual(result["score"], 100)

    def test_risky_scores_lower_than_smooth(self):
        self.assertLess(self.run_variant("risky")["score"], self.run_variant("smooth")["score"])

    def test_higher_limit_removes_overspeed(self):
        result = self.run_variant("standard", {"speed_limit": 130})
        self.assertNotIn("Overspeed", types(result))

    def test_missing_speed_column_is_rejected(self):
        with self.assertRaises(analysis.DataError):
            analysis.load_dataframe("time,velocity\n0,1\n1,2\n2,3\n")

    def test_too_few_rows_is_rejected(self):
        with self.assertRaises(analysis.DataError):
            analysis.load_dataframe("time,speed\n0,1\n")

    def test_bad_setting_is_rejected(self):
        with self.assertRaises(analysis.DataError):
            analysis.clean_config({"speed_limit": "fast"})

    def test_datetime_column_is_supported(self):
        text = "timestamp,speed\n2026-01-01 10:00:00,0\n2026-01-01 10:00:10,20\n2026-01-01 10:00:20,40\n"
        df = analysis.load_dataframe(text)
        self.assertEqual(list(df["t"]), [0.0, 10.0, 20.0])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.client = create_app(os.path.join(self.tmp.name, "test.db")).test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def test_sample_flow(self):
        res = self.client.post("/api/samples/standard", json={})
        self.assertEqual(res.status_code, 201)
        trip = res.get_json()
        self.assertTrue(trip["series"] and trip["events"])
        listing = self.client.get("/api/trips").get_json()
        self.assertEqual(len(listing), 1)
        self.assertEqual(listing[0]["score"], trip["score"])
        self.assertEqual(self.client.get(f"/api/trips/{trip['id']}").status_code, 200)

    def test_same_name_replaces_trip(self):
        self.client.post("/api/samples/standard", json={})
        self.client.post("/api/samples/standard", json={})
        self.assertEqual(len(self.client.get("/api/trips").get_json()), 1)

    def test_upload_and_rerun(self):
        data = {"file": (io.BytesIO(samples.sample_csv("standard").encode()), "trip1.csv")}
        res = self.client.post("/api/trips", data=data, content_type="multipart/form-data")
        self.assertEqual(res.status_code, 201)
        trip = res.get_json()
        again = self.client.post(f"/api/trips/{trip['id']}/rerun", json={"speed_limit": 130}).get_json()
        self.assertNotIn("Overspeed", types(again))
        self.assertGreater(again["score"], trip["score"])

    def test_bad_upload_returns_clear_error(self):
        data = {"file": (io.BytesIO(b"a,b\n1,2\n"), "bad.csv")}
        res = self.client.post("/api/trips", data=data, content_type="multipart/form-data")
        self.assertEqual(res.status_code, 400)
        self.assertIn("speed", res.get_json()["error"])
        res = self.client.post("/api/trips", data={"file": (io.BytesIO(b"x"), "a.txt")},
                               content_type="multipart/form-data")
        self.assertEqual(res.status_code, 400)

    def test_events_export_and_delete(self):
        trip = self.client.post("/api/samples/risky", json={}).get_json()
        csv_res = self.client.get(f"/api/trips/{trip['id']}/events.csv")
        self.assertTrue(csv_res.get_data(as_text=True).startswith("type,start_s"))
        self.assertEqual(self.client.delete(f"/api/trips/{trip['id']}").status_code, 204)
        self.assertEqual(self.client.get(f"/api/trips/{trip['id']}").status_code, 404)

    def test_local_page_on_other_port_is_allowed(self):
        res = self.client.get("/api/trips", headers={"Origin": "http://127.0.0.1:5500"})
        self.assertEqual(res.headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:5500")
        res = self.client.get("/api/trips", headers={"Origin": "https://example.com"})
        self.assertIsNone(res.headers.get("Access-Control-Allow-Origin"))

    def test_frontend_files_are_served(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/css/style.css").status_code, 200)
        self.assertEqual(self.client.get("/js/app.js").status_code, 200)

    def test_unknown_sample(self):
        self.assertEqual(self.client.post("/api/samples/nope", json={}).status_code, 404)


if __name__ == "__main__":
    unittest.main()