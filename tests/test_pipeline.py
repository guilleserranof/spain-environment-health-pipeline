from datetime import date

import pytest

from dtc_project.pipeline import resolve_dates


def test_resolve_dates_daily_incremental() -> None:
    values = resolve_dates("daily_incremental")
    assert len(values) == 1


def test_resolve_dates_backfill() -> None:
    values = resolve_dates("backfill", "2025-01-01", "2025-01-03")
    assert values == [date(2025, 1, 1), date(2025, 1, 2), date(2025, 1, 3)]


def test_resolve_dates_backfill_requires_range() -> None:
    with pytest.raises(ValueError):
        resolve_dates("backfill", "2025-01-01", None)
