from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from dtc_project.models import PartitionMetadata


def daterange(start_date: date, end_date: date) -> list[date]:
    if end_date < start_date:
        raise ValueError("end_date must be greater than or equal to start_date")
    return [start_date + timedelta(days=offset) for offset in range((end_date - start_date).days + 1)]


def iso_week_start(value: date) -> date:
    return value - timedelta(days=value.isoweekday() - 1)


def parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def utc_now() -> datetime:
    return datetime.now(UTC)


def build_partition_metadata(source: str, logical_date: date, grain: str) -> PartitionMetadata:
    if grain == "daily":
        partition_key = (
            f"raw/source={source}/year={logical_date:%Y}/month={logical_date:%m}/day={logical_date:%d}/data.jsonl"
        )
    elif grain == "weekly":
        iso_year, iso_week, _ = logical_date.isocalendar()
        partition_key = (
            f"raw/source={source}/epi_year={iso_year}/epi_week={iso_week:02d}/data.jsonl"
        )
    else:
        raise ValueError(f"Unsupported grain: {grain}")
    return PartitionMetadata(source=source, logical_date=logical_date, partition_key=partition_key, grain=grain)  # type: ignore[arg-type]
