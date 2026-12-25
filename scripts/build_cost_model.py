"""Build the public, version-reviewed ledger without fetching Tesla."""

import calendar
import csv
import json
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from shutil import copyfile

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DOCS = ROOT / "docs"
ADS = DATA / "SGO-2021-01_Incident_Reports_ADS.csv"
RATIO = 0.671
SELF, COLLISION, EV, PD, BI = 1941, 5349, 5810, 6705, 29098
# AAA Your Driving Costs 2026: personal full-coverage insurance, $2,098 a year.
# AAA averages costs over five years and 75,000 miles, or 15,000 miles a year.
HUMAN_DRIVEN = dict(
    label="Human-driven",
    source="AAA Your Driving Costs 2026",
    url="https://newsroom.aaa.com/wp-content/uploads/2026/09/AAA_YDC-Fact-Sheet_2026.pdf",
    year=2026,
    annualInsurance=2098,
    annualMiles=15000,
    perMile=2098 / 15000,
    basis="Personal full-coverage premium for a driver under 65 with more than 6 years of driving experience and no accidents",
)
BANDS = {
    1: [SELF / 4, SELF / 2, SELF],
    2: [COLLISION, EV, PD],
    3: [PD, EV + PD, 2 * PD],
    4: [EV + PD, 2 * (EV + PD), 4 * (EV + PD)],
}


def latest():
    reports = {}
    with ADS.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = row["Report ID"]
            if key not in reports or int(row["Report Version"]) > int(
                reports[key]["Report Version"]
            ):
                reports[key] = row
    return {k: r for k, r in reports.items() if r["Make"].strip().lower() == "tesla"}


def contacts(r, side):
    return [
        k.split(" - ")[1]
        for k, v in r.items()
        if k.startswith(side + " Contact Area - ") and v == "Y"
    ]


def incident(key, r, review, m):
    narrative = r["Narrative"]
    month = datetime.strptime(r["Incident Date"], "%b-%Y").strftime("%Y-%m")
    monitor = "safety monitor" in narrative.lower()
    speed = int(r["SV Precrash Speed (MPH)"]) if r["SV Precrash Speed (MPH)"] else None
    tow, bag, injury = (
        r["Was Any Vehicle Towed?"],
        r["Any Air Bags Deployed?"],
        r["Highest Injury Severity Alleged"],
    )
    reviewed = bool(
        review
        and review["version"] == r["Report Version"]
        and narrative
        and "REDACTED" not in narrative
        and review["pattern"] in list("ABCDEFGH")
    )
    pattern = review["pattern"] if reviewed else "?"
    tier = property_tier = None
    costs = extras = None
    if reviewed:
        property_tier = 2
        if pattern in ("C", "D") and speed is not None and speed <= 5:
            property_tier = 1
        if "Yes" in tow or key in ("13781-17782", "13781-15809"):
            property_tier = 3
        if "Yes" in bag:
            property_tier = 4
        tier = property_tier
        extras = [0, 0, 0]
        if injury.startswith("Minor"):
            tier = 5
            scale = 1 if "W/ Hospitalization" in injury else 0.5
            extras = [BI * scale * x for x in (0.5, 1, 2)]
        costs = [a + b for a, b in zip(BANDS[property_tier], extras)]
    return dict(
        id=key,
        version=int(r["Report Version"]),
        month=month,
        city=r["City"].title(),
        model=r["Model"].title(),
        partner=r["Crash With"],
        speed=speed,
        tow=tow,
        bag=bag,
        injury=injury,
        monitor=monitor,
        teslaContact=contacts(r, "SV"),
        partnerContact=contacts(r, "CP"),
        narrative=narrative,
        pattern=pattern,
        summary=review["summary"] if reviewed else "Pending review",
        tier=tier,
        propertyTier=property_tier,
        injuryCosts=extras,
        costs=costs,
        eligible=pattern in "ABDFG",
        matched=m["first_month"] <= month <= m["end"][:7]
        and not monitor
        and r["City"].title() in m["cities"],
    )


def scenario(rows, miles, band=1, recovery=0, loaded=True, tail=0):
    priced = [r for r in rows if r["costs"]]
    gross = sum(r["costs"][band] for r in priced)
    eligible = sum(r["costs"][band] for r in priced if r["eligible"])
    net = gross - eligible * recovery
    total = net / (RATIO if loaded else 1) + tail
    return dict(
        count=len(priced),
        gross=gross,
        eligible=eligible,
        net=net,
        total=total,
        perMile=total / miles,
    )


def calibrated_miles(m, snapshot):
    """Allocate each Tesla increment across its inclusive dates by car-days."""
    daily = {}
    segments = []
    start = date.fromisoformat(m["start"])
    previous = 0
    for point in ({"date": m["end"], "miles": m["total"]}, snapshot["milestone"]):
        end = date.fromisoformat(point["date"])
        increment = point["miles"] - previous
        if end < start or increment <= 0:
            raise ValueError("Expected increasing Tesla milestone dates and miles")
        # Index every date explicitly so gaps cannot silently inflate other days.
        weights = {}
        for offset in range((end - start).days + 1):
            day = (start + timedelta(days=offset)).isoformat()
            weights[day] = snapshot["dailyActive"][day]
        car_days = sum(weights.values())
        if car_days <= 0 or min(weights.values()) < 0:
            raise ValueError("Invalid unsupervised car-days")
        rate = Fraction(increment, car_days)
        daily.update({day: count * rate for day, count in weights.items()})
        segments.append(
            dict(
                start=start.isoformat(),
                end=end.isoformat(),
                carDays=car_days,
                miles=increment,
                milesPerCarDay=float(rate),
            )
        )
        start, previous = end + timedelta(days=1), point["miles"]
    return daily, segments


def timeline(m):
    """Match month-only NHTSA reports to full months of calibrated exposure."""
    from analyze_tesla_incidents import (
        FleetInterpolator,
        load_fleet_data,
        load_service_stoppages,
    )

    snapshot = json.loads((DATA / "robotaxilog_unsupervised_miles.json").read_text())
    daily, segments = calibrated_miles(m, snapshot)
    # November filings are still incomplete in the December NHTSA release.
    complete_through = "2026-10-31"
    if segments[-1]["end"] < complete_through:
        raise ValueError("Calibration must cover the full final reporting month")
    monthly = Counter()
    for day, miles in daily.items():
        if day <= complete_through:
            monthly[day[:7]] += miles

    # Preserve the separate historical Austin exposure for All ADS sensitivity.
    fleet = FleetInterpolator(load_fleet_data(DATA), field="austin_vehicles")
    excluded, _ = load_service_stoppages(DATA)
    months = []
    cursor = datetime(2025, 6, 25)
    last = datetime(2026, 11, 30)
    while cursor <= last:
        month_end = cursor.replace(day=calendar.monthrange(cursor.year, cursor.month)[1])
        key = cursor.strftime("%Y-%m")
        modeled = fleet.calculate_miles_in_period(cursor, month_end, 115, excluded)[0]
        months.append(
            dict(
                month=key,
                austinModeledMiles=modeled,
                unsupervisedMiles=round(float(monthly[key]), 2),
            )
        )
        cursor = month_end + timedelta(days=1)
    return dict(
        dailyMilesPerVehicle=115,
        fleetSource=snapshot["source"],
        fleetLicense=snapshot["license"],
        fleetAsOf=snapshot["asOf"],
        completeThrough=complete_through,
        segments=segments,
        months=months,
        milestones=[
            dict(date=m["start"], label="Start"),
            dict(date=m["end"], label="Headline cutoff"),
            dict(date=snapshot["milestone"]["date"], label="Counter reading"),
        ],
    )


def build():
    m = json.loads((DATA / "tesla_official_miles.json").read_text())
    if not (
        0 < m["total"] == sum(m["cities"].values())
        and date.fromisoformat(m["start"])
        <= date.fromisoformat(m["end"])
        <= date.fromisoformat(m["verified"])
        and m["start"][:7] <= m["first_month"] <= m["end"][:7]
    ):
        raise ValueError("Check Tesla dates and city sum")
    with (DATA / "reviews.csv").open() as f:
        reviews = {r["id"]: r for r in csv.DictReader(f)}
    reports = latest()
    if reviews.keys() - reports.keys():
        raise ValueError(
            "Missing reviewed IDs. Check for truncated ADS file or schema change."
        )
    rows = sorted(
        [incident(k, r, reviews.get(k), m) for k, r in reports.items()],
        key=lambda r: (r["month"], r["id"]),
        reverse=True,
    )
    pending = [r["id"] for r in rows if not r["tier"]]
    if pending:
        print("::warning::Review required", pending)
    return dict(
        miles=m,
        ratio=RATIO,
        bands=BANDS,
        incidents=rows,
        pending=pending,
        default=scenario([r for r in rows if r["matched"]], m["total"]),
        benchmarks=dict(humanDriven=HUMAN_DRIVEN),
        timeline=timeline(m),
    )


if __name__ == "__main__":
    result = build()
    (DOCS / "data").mkdir(exist_ok=True)
    (DOCS / "data/cost.json").write_text(json.dumps(result, indent=2) + "\n")
    copyfile(DATA / "analysis_results.json", DOCS / "data.json")
    print(result["default"])
