"""Snapshot daily fleet counts from The Robotaxi Log (CC BY 4.0)."""

import argparse
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

SOURCE = "https://robotaxilog.com"
OUTPUT = Path(__file__).resolve().parents[1] / "data/robotaxilog_unsupervised_miles.json"
DAY = timedelta(days=1)


def read_api(name, directory):
    if directory:
        return json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))
    request = Request(
        f"{SOURCE}/api/{name}", headers={"User-Agent": "RobotaxiSafetyTracker/1.0"}
    )
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def daily_counts(cars, through):
    """Count all cities, including each deprecated car's final active day."""
    changes = Counter()
    for car in cars:
        if car["unsupervised"] is not True or car["testVehicle"]:
            continue
        first = date.fromisoformat(car["firstSeen"])
        if first > through:
            continue
        changes[first] += 1
        if car["deprecated"]:
            last = date.fromisoformat(car.get("retiredOn") or car["lastSeen"])
            if last < first:
                raise ValueError("Vehicle retired before first sighting")
            changes[last + DAY] -= 1

    if not changes:
        raise ValueError("No unsupervised vehicles in snapshot")
    counts = {}
    active = 0
    day = min(changes)
    while day <= through:
        active += changes[day]
        counts[day.isoformat()] = active
        day += DAY
    return counts


def snapshot(directory):
    cars = read_api("cars", directory)["cars"]
    points = read_api("miles", directory)["points"]
    summary = read_api("summary", directory)
    through = date.fromisoformat(summary["day"])
    # Use the reported counter reading, never the extrapolated live estimate.
    basis = summary["miles"]["basis"]
    if not any(
        p["day"] == basis["day"] and p["miles"] == basis["miles"] for p in points
    ) or date.fromisoformat(basis["day"]) > through:
        raise ValueError("Mileage basis disagrees with the dated counter readings")
    return {
        "source": SOURCE,
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "asOf": through.isoformat(),
        "milestone": {"date": basis["day"], "miles": basis["miles"]},
        "dailyActive": daily_counts(cars, through),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--from-dir", type=Path, help="Read cars, miles and summary JSON offline"
    )
    result = snapshot(parser.parse_args().from_dir)
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(result['dailyActive'])} days through {result['asOf']} to {OUTPUT}")
