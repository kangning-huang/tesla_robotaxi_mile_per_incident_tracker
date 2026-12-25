"""Build the public, version-reviewed ledger without fetching Tesla."""

import csv
import json
from datetime import date, datetime
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DOCS = ROOT / "docs"
ADS = DATA / "SGO-2021-01_Incident_Reports_ADS.csv"
RATIO = 0.671
SELF, COLLISION, EV, PD, BI = 1941, 5349, 5810, 6705, 29098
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
    )


if __name__ == "__main__":
    result = build()
    (DOCS / "data").mkdir(exist_ok=True)
    (DOCS / "data/cost.json").write_text(json.dumps(result, indent=2) + "\n")
    copyfile(DATA / "analysis_results.json", DOCS / "data.json")
    print(result["default"])
