"""Austin historical fleet estimate. Never used to price insurance."""

import calendar
import json
from datetime import datetime, timedelta
from pathlib import Path
from build_cost_model import latest


class FleetInterpolator:
    """Interpolate fleet size for any given date based on fleet snapshots.

    Uses fleet counts interpolated linearly between known data points.
    Missing days are filled via linear interpolation.
    """

    def __init__(
        self,
        snapshots: list[dict],
        field: str = "austin_vehicles",
        label: str = "total",
    ):
        """Initialize with fleet snapshots.

        Args:
            snapshots: List of snapshot dicts with 'date' and fleet count fields.
            field: The field name to extract fleet count from (e.g. 'austin_vehicles'
                   or 'austin_active_vehicles').
            label: Human-readable label for logging (e.g. 'total' or 'active').
        """
        self.snapshots = []
        self.label = label
        skipped_count = 0
        for s in snapshots:
            total = s.get(field)
            if total is not None:
                dt = datetime.strptime(s["date"], "%Y-%m-%d")
                self.snapshots.append((dt, total))
            else:
                skipped_count += 1
        self.snapshots.sort(key=lambda x: x[0])

        print(
            f"  FleetInterpolator ({label}): {len(self.snapshots)} fleet data points "
            f"({skipped_count} snapshots without {field} skipped, interpolating between known dates)"
        )

    def get_fleet_size(self, target_date: datetime) -> int:
        """Get interpolated fleet size for a specific date."""
        if not self.snapshots:
            raise ValueError("Missing fleet observations")

        before = None
        after = None

        for dt, count in self.snapshots:
            if dt <= target_date:
                before = (dt, count)
            if dt >= target_date and after is None:
                after = (dt, count)

        if before is None:
            return self.snapshots[0][1]
        if after is None:
            return before[1]
        if before[0] == after[0]:
            return before[1]

        total_days = (after[0] - before[0]).days
        elapsed_days = (target_date - before[0]).days
        ratio = elapsed_days / total_days if total_days > 0 else 0

        return int(before[1] + (after[1] - before[1]) * ratio)

    def calculate_miles_in_period(
        self,
        start_date: datetime,
        end_date: datetime,
        daily_miles_per_vehicle: int,
        excluded_dates: set[str] | None = None,
    ) -> tuple[int, list[dict]]:
        """Calculate total miles driven in a period with day-by-day fleet tracking.

        Args:
            excluded_dates: Set of date strings (YYYY-MM-DD) to skip (e.g. service stoppages).
        """
        total_miles = 0
        daily_breakdown = []

        current_date = start_date
        while current_date <= end_date:
            date_str = current_date.strftime("%Y-%m-%d")
            fleet_size = self.get_fleet_size(current_date)

            if excluded_dates and date_str in excluded_dates:
                day_miles = 0
            else:
                day_miles = fleet_size * daily_miles_per_vehicle

            total_miles += day_miles

            daily_breakdown.append(
                {
                    "date": date_str,
                    "fleet_size": fleet_size,
                    "daily_miles": day_miles,
                    "excluded": date_str in excluded_dates if excluded_dates else False,
                }
            )

            current_date += timedelta(days=1)

        return total_miles, daily_breakdown


def load_fleet_data(data_dir: Path) -> list[dict]:
    """Load fleet size snapshots from JSON, enriched with active fleet data.

    Loads fleet_data.json (total fleet snapshots). Active fleet data from
    fleet_growth_active.json is also loaded and merged. MPI calculations
    are available for both total fleet (austin_vehicles) and active fleet
    (austin_active_vehicles).
    """
    fleet_file = data_dir / "fleet_data.json"

    if not fleet_file.exists():
        print(f"Warning: Fleet data not found: {fleet_file}")
        return []

    with open(fleet_file) as f:
        data = json.load(f)

    snapshots = data.get("snapshots", [])
    print(f"  Loaded {len(snapshots)} fleet snapshots")

    # Overlay active fleet data from fleet_growth_active.json
    active_file = data_dir / "fleet_growth_active.json"
    if active_file.exists():
        try:
            with open(active_file) as f:
                active_data = json.load(f)

            active_points = active_data.get("data", [])
            if active_points:
                # Build lookup by date
                active_by_date = {}
                for pt in active_points:
                    date = pt.get("date")
                    if date:
                        active_by_date[date] = pt

                # Merge active counts into existing snapshots
                merged_count = 0
                for snapshot in snapshots:
                    date = snapshot.get("date")
                    if date and date in active_by_date:
                        apt = active_by_date[date]
                        if apt.get("austin") is not None:
                            snapshot["austin_active_vehicles"] = apt["austin"]
                            merged_count += 1
                        if apt.get("bayarea") is not None:
                            snapshot["bayarea_active_vehicles"] = apt["bayarea"]

                # Add active-only dates that don't have a snapshot yet
                existing_dates = {s["date"] for s in snapshots}
                new_count = 0
                for date, apt in active_by_date.items():
                    if date not in existing_dates and apt.get("austin") is not None:
                        snapshots.append(
                            {
                                "date": date,
                                "austin_vehicles": None,
                                "bayarea_vehicles": None,
                                "total_robotaxi": None,
                                "austin_active_vehicles": apt.get("austin"),
                                "bayarea_active_vehicles": apt.get("bayarea"),
                                "source": "robotaxitracker.com (active)",
                                "notes": "Active fleet from fleet_growth_active.json",
                            }
                        )
                        new_count += 1

                snapshots.sort(key=lambda s: s["date"])
                print(
                    f"  Active fleet data: merged {merged_count} snapshots, added {new_count} new"
                )
        except (json.JSONDecodeError, IOError) as e:
            print(f"  Warning: Could not load active fleet data: {e}")
    else:
        print(
            f"  Note: No active fleet data file ({active_file.name}), using total fleet counts"
        )

    return snapshots


def load_service_stoppages(data_dir: Path) -> tuple[set[str], list[dict]]:
    """Load service stoppage dates from JSON.

    Returns:
        A tuple of (set of excluded date strings, list of stoppage records).
    """
    stoppages_file = data_dir / "service_stoppages.json"

    if not stoppages_file.exists():
        print(f"  No service stoppages file found: {stoppages_file}")
        return set(), []

    with open(stoppages_file) as f:
        data = json.load(f)

    stoppages = data.get("stoppages", [])
    excluded_dates = set()
    for stoppage in stoppages:
        for date_str in stoppage.get("dates", []):
            excluded_dates.add(date_str)

    print(
        f"  Loaded {len(stoppages)} service stoppage event(s) covering {len(excluded_dates)} day(s)"
    )
    for stoppage in stoppages:
        dates = stoppage.get("dates", [])
        reason = stoppage.get("reason", "Unknown")
        print(f"    - {reason}: {', '.join(dates)}")

    return excluded_dates, stoppages


def series(reports, fleet, excluded, start, daily):
    """Allocate each interval's miles equally to reports in its ending month."""
    cursor = start
    items = []
    total = 0
    for month in sorted(reports):
        end = month.replace(day=calendar.monthrange(month.year, month.month)[1])
        miles, _ = fleet.calculate_miles_in_period(cursor, end, daily, excluded)
        total += miles
        cursor = end + timedelta(days=1)
        ids = reports[month]
        cumulative = len(items) + len(ids)
        for key in sorted(ids):
            items.append(
                dict(
                    report_id=key,
                    incident_date=month.strftime("%Y-%m"),
                    mpi_since_previous=miles / len(ids),
                    cumulative_miles=total,
                    cumulative_incidents=cumulative,
                    cumulative_mpi=total / cumulative,
                )
            )
    return dict(
        incidents=items,
        trend_analysis={},
        summary=dict(
            total_miles=total,
            cumulative_mpi=total / len(items),
            latest_mpi=items[-1]["mpi_since_previous"],
        ),
    )


def main():
    data = Path(__file__).resolve().parents[1] / "data"
    snapshots = load_fleet_data(data)
    excluded, stoppages = load_service_stoppages(data)
    months = {}
    for key, row in latest().items():
        if row["City"].strip().lower() == "austin":
            month = datetime.strptime(row["Incident Date"], "%b-%Y")
            months.setdefault(month, []).append(key)
    start = datetime(2025, 6, 25)
    daily = 115

    def calculate(field, label):
        return series(
            months,
            FleetInterpolator(snapshots, field=field, label=label),
            excluded,
            start,
            daily,
        )

    result = calculate("austin_vehicles", "total")
    result.update(
        analysis_date=datetime.now().isoformat(),
        service_start=start.date().isoformat(),
        data_source="nhtsa",
        fleet_data_source="total",
        daily_miles_assumption=daily,
        incident_count=len(result["incidents"]),
        excluded_dates=sorted(excluded),
        service_stoppages=stoppages,
        active_fleet=calculate("austin_active_vehicles", "active"),
    )
    (data / "analysis_results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )
    print(result["incident_count"], result["summary"])


if __name__ == "__main__":
    main()
