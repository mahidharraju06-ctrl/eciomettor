"""Automated checks for the eight mandatory requirements.  Run:  python -m unittest -v

Each test uses a temporary database, so your real data is never touched.
"""
import os
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock

import numpy as np
import requests

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["ECO_DB"] = _tmp.name
os.remove(_tmp.name)   # let the app create and seed a fresh database

import analytics, scraper, validators   # noqa: E402
from app import app                     # noqa: E402
from db import get_conn, rows           # noqa: E402

client = app.test_client()


def get(path):
    r = client.get(path)
    return r.status_code, (r.get_json() if r.is_json else r.data)


def post(path, payload):
    r = client.post(path, json=payload)
    return r.status_code, r.get_json()


class Requirement1_NumPyStatistics(unittest.TestCase):
    def test_total_average_max_min(self):
        s = analytics.numpy_stats([10, 20, 30, 40])
        self.assertEqual((s["total"], s["average"], s["maximum"], s["minimum"]), (100, 25, 40, 10))

    def test_empty_input_is_safe(self):
        self.assertEqual(analytics.numpy_stats([])["total"], 0)

    def test_api_matches_database(self):
        conn = get_conn()
        expected = conn.execute("SELECT SUM(consumption) FROM readings WHERE days>0").fetchone()[0]
        _, stats = get("/api/consumption/stats")
        self.assertAlmostEqual(stats["total"], expected, places=1)


class Requirement2_PandasComparison(unittest.TestCase):
    def test_compare_buildings(self):
        df = analytics.readings_df(get_conn())
        cmp = analytics.compare_buildings(df)
        self.assertEqual(len(cmp), 5)
        self.assertAlmostEqual(sum(r["share_pct"] for r in cmp), 100, delta=0.5)
        top = max(cmp, key=lambda r: r["total_kwh"])["type"]
        self.assertEqual(top, "Commercial")

    def test_daily_weekly_monthly_groups(self):
        df = analytics.readings_df(get_conn())
        daily = analytics.period_summary(df, "daily")["overall"]
        weekly = analytics.period_summary(df, "weekly")["overall"]
        monthly = analytics.period_summary(df, "monthly")["overall"]
        self.assertGreaterEqual(len(daily), 30)
        self.assertLess(len(weekly), len(daily))
        self.assertLess(len(monthly), len(weekly))
        self.assertAlmostEqual(sum(r["total_kwh"] for r in daily), sum(r["total_kwh"] for r in monthly), places=1)


class Requirement3_RegexValidation(unittest.TestCase):
    def test_ids(self):
        self.assertTrue(validators.matches("consumer_id", "CON-001"))
        for bad in ("CON-1", "con-001", "CON-0011", "X-001"):
            self.assertFalse(validators.matches("consumer_id", bad), bad)
        self.assertTrue(validators.matches("meter_number", "MTR-10001"))
        self.assertFalse(validators.matches("meter_number", "MTR-1001"))
        self.assertTrue(validators.matches("billing_id", "BILL-202611-001"))
        for bad in ("BILL-202613-001", "BILL-202611-1", "BILL-2026-001"):
            self.assertFalse(validators.matches("billing_id", bad), bad)

    def test_dates_and_amounts(self):
        self.assertTrue(validators.matches("date", "2026-11-30"))
        self.assertFalse(validators.matches("date", "30-11-2026"))
        with self.assertRaises(validators.ApiError):
            validators.parse_date("2026-02-30")       # right format, not a real date
        self.assertTrue(validators.matches("amount", "1250.50"))
        for bad in ("-5", "12.345", "abc", "1,000"):
            self.assertFalse(validators.matches("amount", bad), bad)

    def test_api_rejects_bad_ids(self):
        code, data = post("/api/consumers", {"consumer_id": "BAD", "name": "Test User", "phone": "9876543210", "address": "Some address"})
        self.assertEqual(code, 400)
        self.assertIn("Consumer ID", data["error"])


class Requirement4_RequestsBeautifulSoup(unittest.TestCase):
    HTML = """<html><head><title>Sample Utility</title><meta name="description" content="Demo page"></head><body>
      <a href="/tariff-order-2026.pdf">Tariff order 2026-27 for domestic consumers</a>
      <a href="/rooftop">Rooftop solar programme details</a><a href="/contact">Contact us</a>
      <a href="javascript:void(0)">Renewable energy news</a></body></html>"""

    def test_parser_extracts_relevant_links(self):
        out = scraper.parse_page(self.HTML, "https://example.gov.in/")
        self.assertEqual(out["page_title"], "Sample Utility")
        links = [i["link"] for i in out["items"]]
        self.assertIn("https://example.gov.in/tariff-order-2026.pdf", links)
        self.assertEqual(len(out["items"]), 2)           # 'Contact us' and the javascript link are ignored

    def test_fetch_success_with_source_and_date(self):
        fake = mock.Mock(status_code=200, text=self.HTML)
        fake.raise_for_status = lambda: None
        with mock.patch("scraper.requests.get", return_value=fake), mock.patch("scraper.allowed_by_robots", return_value=True):
            res = scraper.fetch_source("BESCOM")
        self.assertIsNone(res["error"])
        self.assertEqual(res["url"], "https://bescom.karnataka.gov.in/")
        self.assertEqual(res["retrieved_on"], date.today().isoformat())

    def test_errors_are_readable(self):
        cases = {requests.exceptions.Timeout(): "did not respond", requests.exceptions.ConnectionError(): "Could not connect",
                 requests.exceptions.SSLError(): "SSL"}
        for exc, text in cases.items():
            with mock.patch("scraper.requests.get", side_effect=exc):
                self.assertIn(text, scraper.fetch_source("MNRE")["error"])

    def test_unknown_source_rejected(self):
        code, data = post("/api/public-info/fetch", {"source": "RANDOM-SITE"})
        self.assertEqual(code, 400)


class Requirement5_ExcessiveConsumption(unittest.TestCase):
    def test_150_percent_rule(self):
        self.assertFalse(analytics.flag_series([10, 10, 10, 15])[3]["high"])    # exactly 150% is not 'exceeding'
        self.assertTrue(analytics.flag_series([10, 10, 10, 15.01])[3]["high"])  # just above 150% of the average of 10
        self.assertTrue(analytics.flag_series([10, 10, 10, 30])[3]["high"])

    def test_needs_three_previous_readings(self):
        flags = analytics.flag_series([10, 10, 100])
        self.assertFalse(flags[2]["high"])      # only two earlier readings -> not evaluated
        self.assertTrue(analytics.flag_series([10, 10, 10, 100])[3]["high"])

    def test_dashboard_alerts_from_demo_data(self):
        _, dash = get("/api/dashboard")
        self.assertEqual({a["meter_number"] for a in dash["alerts"]}, {"MTR-10003", "MTR-10005"})


class Requirement6_BillsAndTariffs(unittest.TestCase):
    def test_demo_tariffs(self):
        for b in rows(get_conn(), "SELECT bl.*, b.type FROM bills bl JOIN meters m ON m.id=bl.meter_id JOIN buildings b ON b.id=m.building_id"):
            self.assertEqual(b["rate"], 6.0 if b["type"] == "Residential" else 9.0)
            self.assertAlmostEqual(b["amount"], round(b["units"] * b["rate"], 2), places=2)

    def test_generate_download_and_duplicates(self):
        end = date.today().isoformat()
        start = (date.today() - timedelta(days=4)).isoformat()
        code, bill = post("/api/bills", {"meter_id": 1, "period_start": start, "period_end": end})
        self.assertEqual(code, 201)
        self.assertRegex(bill["bill_id"], r"^BILL-20\d{4}-\d{3}$")
        code, _ = post("/api/bills", {"meter_id": 1, "period_start": start, "period_end": end})
        self.assertEqual(code, 409)             # duplicate / overlapping period is refused
        pdf = client.get(f"/api/bills/{bill['bill_id']}/pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.data.startswith(b"%PDF"))

    def test_tariff_is_configurable(self):
        r = client.put("/api/settings", json={"tariff_residential": "6.50"})
        self.assertEqual(r.get_json()["tariff_residential"], 6.5)
        client.put("/api/settings", json={"tariff_residential": "6"})
        self.assertEqual(client.put("/api/settings", json={"tariff_residential": "-1"}).status_code, 400)


class Requirement7_Sustainability(unittest.TestCase):
    def test_carbon_uses_configurable_factor(self):
        _, s = get("/api/sustainability")
        t = s["totals"]
        self.assertAlmostEqual(t["carbon_kg"], t["grid_kwh"] * s["emission_factor"], delta=1)
        self.assertGreater(len(s["recommendations"]), 3)
        client.put("/api/settings", json={"emission_factor": "0.5"})
        _, s2 = get("/api/sustainability")
        client.put("/api/settings", json={"emission_factor": "0.82"})
        self.assertLess(s2["totals"]["carbon_kg"], t["carbon_kg"])

    def test_renewable_rules(self):
        day = (date.today() - timedelta(days=1)).isoformat()
        code, data = post("/api/renewable", {"building_id": 1, "record_date": day, "renewable_kwh": "5"})
        self.assertEqual(code, 409)             # demo data already has this day
        future = (date.today() + timedelta(days=3)).isoformat()
        self.assertEqual(post("/api/renewable", {"building_id": 1, "record_date": future, "renewable_kwh": "1"})[0], 400)

    def test_history_record(self):
        month = (date.today() - timedelta(days=1)).strftime("%Y-%m")
        code, data = post("/api/sustainability/history", {"month": month})
        self.assertEqual(code, 201)
        code, data = post("/api/sustainability/history", {"month": month})
        self.assertTrue(data["updated"])        # saving again updates, never duplicates
        count = get_conn().execute("SELECT COUNT(*) FROM environment_history WHERE month=?", (month,)).fetchone()[0]
        self.assertEqual(count, 1)


class Requirement8_Reports(unittest.TestCase):
    def test_three_reports_in_pdf_and_csv(self):
        for kind in ("bills", "consumption", "sustainability"):
            pdf = client.get(f"/api/reports/{kind}?format=pdf")
            csv = client.get(f"/api/reports/{kind}?format=csv")
            self.assertEqual(pdf.status_code, 200, kind)
            self.assertTrue(pdf.data.startswith(b"%PDF"), kind)
            self.assertEqual(csv.status_code, 200, kind)
            self.assertGreater(len(csv.data.decode().splitlines()), 2, kind)
            self.assertIn("attachment", csv.headers["Content-Disposition"])


class ConsumptionAndManagementRules(unittest.TestCase):
    def test_previous_reading_and_subtraction(self):
        _, info = get("/api/readings/previous?meter_id=2")
        prev = info["previous"]
        self.assertGreater(prev["reading_value"], 0)           # the previous reading is retrieved automatically
        # a new meter has no previous reading; its first reading is an opening reading
        code, _ = post("/api/meters", {"meter_number": "MTR-10006", "building_id": 2, "installed_on": "2026-01-01", "status": "Active"})
        self.assertEqual(code, 201)
        mid = [m for m in get("/api/meters")[1] if m["meter_number"] == "MTR-10006"][0]["id"]
        d0 = (date.today() - timedelta(days=2)).isoformat()
        code, r = post("/api/readings", {"meter_id": mid, "reading_date": d0, "reading_value": "100"})
        self.assertTrue(r["opening"] and r["consumption"] == 0)
        code, r = post("/api/readings", {"meter_id": mid, "reading_date": (date.today() - timedelta(days=1)).isoformat(), "reading_value": "112.5"})
        self.assertEqual((r["previous_value"], r["consumption"]), (100, 12.5))

    def test_invalid_readings_rejected(self):
        _, info = get("/api/readings/previous?meter_id=1")
        last = info["previous"]
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        bad = [{"reading_date": tomorrow, "reading_value": "99999"},                    # future date
               {"reading_date": last["reading_date"], "reading_value": "99999"},         # duplicate date
               {"reading_date": "2026-13-01", "reading_value": "10"},                    # bad date
               {"reading_date": date.today().isoformat(), "reading_value": "-5"},        # negative
               {"reading_date": date.today().isoformat(), "reading_value": "abc"}]       # not a number
        for payload in bad:
            code, data = post("/api/readings", {"meter_id": 1, **payload})
            self.assertIn(code, (400, 409), payload)
            self.assertTrue(data["error"])

    def test_duplicates_and_search(self):
        code, _ = post("/api/consumers", {"consumer_id": "CON-001", "name": "Dup User", "phone": "9000000099", "address": "Somewhere 1"})
        self.assertEqual(code, 409)
        code, _ = post("/api/meters", {"meter_number": "MTR-10001", "building_id": 1, "installed_on": "2026-01-01", "status": "Active"})
        self.assertEqual(code, 409)
        _, found = get("/api/consumers?q=Anita")
        self.assertEqual([c["consumer_id"] for c in found], ["CON-001"])
        self.assertEqual(client.delete("/api/consumers/1").status_code, 409)   # still owns a building


if __name__ == "__main__":
    unittest.main(verbosity=2)
