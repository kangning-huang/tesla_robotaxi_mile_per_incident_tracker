# Robotaxi Safety Tracker

[The insurance model](https://robotaxi-safety-tracker.com/) runs as a static GitHub Pages site. The Python builders use only the standard library. The fleet scrapers and browser checks have additional dependencies in requirements.txt.

## Preview and review

Run from the repository root with Python 3.11 or newer.

```sh
python3 scripts/analyze_tesla_incidents.py
python3 scripts/build_cost_model.py
python3 -m unittest discover -s tests -v
python3 -m http.server 8317 --bind 127.0.0.1 --directory docs
```

Open http://127.0.0.1:8317/ and use **Link to scenario** to reproduce any model setting. In another terminal run `python3 tests/browser.py` with Playwright and Google Chrome installed. Screenshots go to /tmp/rt-*.png. Tests pin the December 2026 snapshot. Reconcile expected totals with new filings before changing the fixtures. The scheduled build does not freeze the incident count.

## Daily data

The daily workflow downloads [NHTSA filings](https://static.nhtsa.gov/odi/ffdd/sgo-2021-01/SGO-2021-01_Incident_Reports_ADS.csv) and runs both builders. The highest numeric version wins before filtering by make or city. The cost model reads the current ADS file only. The pre-June 2025 archive has no Tesla ADS reports. The separate Austin estimate uses interpolated fleet counts, 115 miles per vehicle per day and recorded service stoppages. Each interval ends on the last day of a month with reports. We allocate interval mileage equally to that month's reports. The weekly email uses this series.

New or amended filings appear as pending in docs/data/cost.json. Review the narrative, safety monitor wording, contacts, alleged injury, tow, airbags and speed. Update data/reviews.csv with the exact ID, version, pattern and plain-English summary. Check tier logic in scripts/build_cost_model.py before pricing any new injury category or unusual property damage. Unreviewed reports remain visible without a price. A missing previously reviewed ID fails the build.

Patterns A, B, D, F and G are rear impacts, reversing vehicles, pedicab or scooter contacts, sideswipes or chain crashes, and cross traffic. They qualify for assumed recovery. C covers fixed objects and road hazards, E animals or debris and H a parked vehicle struck under remote control. These assignments do not determine fault.

## Update the mileage snapshot

1. Open [Tesla’s safety report](https://www.tesla.com/robotaxi/safety) manually. Record the reported period and city table. Ignore the live estimate.
2. Increment version in data/tesla_official_miles.json. Replace start, end, verified, headline, total and cities. Confirm the monitor exclusions are unchanged. Set first_month to the first incident month to include after reviewing the boundary month. All five January 2026 filings mention a monitor.
3. Run both builders, review the city sum, matching counts, benchmarks and tests, then commit the inputs and generated JSON together. If the report changes city coverage, revise the dated commentary on expansion.html. No Actions job requests Tesla.

## Interpreting results

The homepage documents and links each benchmark. Tier prices and recovery shares are scenario assumptions. The initial scenario uses base severity and zero recovery. Divide retained losses by 0.671 for the personal insurance proxy, add one optional settlement and divide by reported miles. All-history mode deliberately reuses a shorter exposure for sensitivity. The profit calculator estimates changes only. It assumes unchanged non-insurance costs and fare revenue proportional to paid miles.

The deployment workflow rebuilds the public cost file and copies the Austin series into docs/data.json. Hosting and custom domain settings stay in GitHub Pages. No CNAME file was present in the original tree.
