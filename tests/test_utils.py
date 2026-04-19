from datetime import date

from dtc_project.utils import build_partition_metadata, daterange, iso_week_start


def test_daterange_inclusive() -> None:
    values = daterange(date(2025, 1, 1), date(2025, 1, 3))
    assert values == [date(2025, 1, 1), date(2025, 1, 2), date(2025, 1, 3)]


def test_iso_week_start() -> None:
    assert iso_week_start(date(2025, 1, 8)) == date(2025, 1, 6)


def test_build_partition_metadata_for_daily_and_weekly() -> None:
    daily = build_partition_metadata("aemet", date(2025, 1, 8), "daily")
    weekly = build_partition_metadata("sivira", date(2025, 1, 6), "weekly")

    assert daily.partition_key == "raw/source=aemet/year=2025/month=01/day=08/data.jsonl"
    assert weekly.partition_key == "raw/source=sivira/epi_year=2025/epi_week=02/data.jsonl"


def test_build_partition_metadata_for_weekly_uses_iso_year() -> None:
    weekly = build_partition_metadata("sivira", date(2024, 12, 30), "weekly")

    assert weekly.partition_key == "raw/source=sivira/epi_year=2025/epi_week=01/data.jsonl"
