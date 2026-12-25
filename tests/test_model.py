"""Regression checks for the 15 December 2026 ADS snapshot."""

import csv, json, statistics, unittest
from collections import Counter
from datetime import date
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
from scripts.build_cost_model import (
    ADS, DATA, DOCS, build, calibrated_miles, scenario, incident, latest,
)
from scripts.fetch_robotaxilog_miles import daily_counts


class Model(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build()
        cls.rows = cls.data["incidents"]
        cls.matched = [r for r in cls.rows if r["matched"]]

    def test_snapshot(self):
        rows = self.rows
        self.assertEqual((len(rows), len(set(r["id"] for r in rows))), (66, 66))
        self.assertEqual(
            Counter(r["city"] for r in rows),
            dict(Austin=50, Dallas=12, Houston=3, Tampa=1),
        )
        self.assertEqual(
            Counter(r["model"] for r in rows), {"Model Y": 51, "Cybercab": 15}
        )
        self.assertEqual(statistics.median(r["speed"] for r in rows), 1)
        self.assertEqual(sum(r["eligible"] for r in rows), 36)
        self.assertEqual(len(self.matched), 45)
        self.assertEqual(
            sum(r["monitor"] for r in rows if "2026-02" <= r["month"] <= "2026-10"), 4
        )
        self.assertEqual(self.data["pending"], [])
        self.assertEqual(self.data["miles"]["total"], 3112541)
        self.assertEqual(
            Counter(r["tier"] for r in rows), {1: 21, 2: 28, 3: 10, 4: 3, 5: 4}
        )

    def test_amendments(self):
        with ADS.open(encoding="utf-8-sig", newline="") as f:
            raw = list(csv.DictReader(f))
        for row in self.rows:
            source = max(
                (r for r in raw if r["Report ID"] == row["id"]),
                key=lambda r: int(r["Report Version"]),
            )
            self.assertEqual(row["version"], int(source["Report Version"]))
            self.assertEqual(row["narrative"], source["Narrative"])
            self.assertTrue(row["teslaContact"])
            self.assertEqual(
                row["monitor"], "safety monitor" in source["Narrative"].lower()
            )
            if row["id"] == "13781-11375":
                self.assertEqual(
                    (row["version"], row["injury"], row["tier"]),
                    (4, "Minor W/ Hospitalization", 5),
                )
        key = "13781-11375"
        pending = incident(key, latest()[key], {"version": "3"}, self.data["miles"])
        self.assertIsNone(pending["costs"])

    def test_math(self):
        miles = 3112541
        for rows, expected in [
            (self.rows, [338122.25, 519759.5, 764249]),
            (self.matched, [227728.25, 356319.5, 537914]),
        ]:
            for i, gross in enumerate(expected):
                self.assertEqual(scenario(rows, miles, i)["gross"], gross)
        for recovery, net in [(0, 356319.5), (0.5, 218312.5), (1, 80305.5)]:
            for loaded in [True, False]:
                for tail in [0, 250000, 1000000, 5000000]:
                    result = scenario(self.matched, miles, 1, recovery, loaded, tail)
                    total = net * (1000 / 671 if loaded else 1) + tail
                    self.assertEqual(result["net"], net)
                    self.assertAlmostEqual(result["total"], total)
                    self.assertAlmostEqual(result["perMile"], total / miles)

    def test_active_days(self):
        car = dict(firstSeen="2026-01-22", lastSeen="2026-01-23", city="Austin",
                   unsupervised=True, testVehicle=False, deprecated=False)
        cars = [
            car,
            dict(car, city="Dallas", deprecated=True, retiredOn="2026-01-24"),
            dict(car, deprecated=True, retiredOn=None, firstSeen="2026-01-23"),
            dict(car, testVehicle=True),
            dict(car, unsupervised=False),
        ]
        self.assertEqual(daily_counts(cars, date(2026, 1, 25)), {
            "2026-01-22": 2, "2026-01-23": 3, "2026-01-24": 2, "2026-01-25": 1,
        })

    def test_calibration(self):
        snapshot = json.loads((DATA / "robotaxilog_unsupervised_miles.json").read_text())
        daily, segments = calibrated_miles(self.data["miles"], snapshot)
        self.assertEqual((min(daily), max(daily)), ("2026-01-22", "2026-12-14"))
        self.assertEqual([s["carDays"] for s in segments], [35772, 80896])
        self.assertEqual(sum(v for d, v in daily.items() if d <= "2026-10-18"), 3112541)
        self.assertEqual(sum(v for d, v in daily.items() if d >= "2026-10-19"), 11161985)
        self.assertEqual(sum(daily.values()), 14274526)
        for month in self.data["timeline"]["months"]:
            if "2026-01" <= month["month"] <= "2026-10":
                miles = sum(v for d, v in daily.items() if d[:7] == month["month"])
                self.assertAlmostEqual(month["unsupervisedMiles"], float(miles), places=2)

    def test_timeline(self):
        months = self.data["timeline"]["months"]
        self.assertEqual(months[0]["month"], "2025-06")
        self.assertEqual(months[-1]["month"], "2026-11")
        self.assertEqual(
            sum(r["austinModeledMiles"] for r in months),
            json.loads((DOCS / "data.json").read_text())["summary"]["total_miles"],
        )
        trend = [r for r in months if r["unsupervisedMiles"]]
        self.assertEqual([r["month"] for r in trend], [f"2026-{i:02}" for i in range(1, 11)])
        self.assertGreater(trend[-1]["unsupervisedMiles"], 2500000)
        self.assertEqual(trend[-1]["unsupervisedMiles"], 2574019.81)
        miles = sum(r["unsupervisedMiles"] for r in trend)
        self.assertAlmostEqual(miles, 4848736.33)
        self.assertEqual(round(scenario(self.matched, miles)["perMile"], 4), 0.1095)
        self.assertEqual(round(self.data["default"]["perMile"], 4), 0.1706)

    def test_human_driven_benchmark(self):
        human = self.data["benchmarks"]["humanDriven"]
        self.assertEqual((human["annualInsurance"], human["annualMiles"]), (2098, 15000))
        self.assertAlmostEqual(human["perMile"], 2098 / 15000)
        self.assertEqual(round(human["perMile"], 3), 0.140)
        self.assertEqual(human["year"], 2026)
        self.assertTrue(human["url"].startswith("https://newsroom.aaa.com/"))
        published = json.loads((DOCS / "data/cost.json").read_text())
        self.assertEqual(published["benchmarks"], self.data["benchmarks"])

    def test_public_files(self):
        self.assertEqual(
            json.loads((DOCS / "data/cost.json").read_text()),
            json.loads(json.dumps(self.data)),
        )
        history = json.loads((DOCS / "data.json").read_text())
        self.assertEqual(history["incident_count"], 50)
        self.assertEqual(
            {r["report_id"] for r in history["incidents"]},
            {r["id"] for r in self.rows if r["city"] == "Austin"},
        )
        self.assertAlmostEqual(
            sum(r["mpi_since_previous"] for r in history["incidents"]),
            history["summary"]["total_miles"],
        )
        routes = {
            urlparse(e.text).path
            for e in ET.parse(DOCS / "sitemap.xml").findall(".//{*}loc")
        }
        self.assertEqual(len(routes), 11)
        for path in routes:
            self.assertTrue((DOCS / (path[1:] or "index.html")).is_file())
