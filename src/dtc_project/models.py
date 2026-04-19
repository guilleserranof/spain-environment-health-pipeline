from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal


RunMode = Literal["backfill", "daily_incremental"]


@dataclass(frozen=True)
class PartitionMetadata:
    source: str
    logical_date: date
    partition_key: str
    grain: Literal["daily", "weekly"]


@dataclass(frozen=True)
class ExtractionRequest:
    source: str
    logical_date: date
    mode: RunMode
    execution_ts: datetime


@dataclass(frozen=True)
class ExtractResult:
    metadata: PartitionMetadata
    records: list[dict]


@dataclass(frozen=True)
class PersistResult:
    metadata: PartitionMetadata
    uri: str
    already_exists: bool
    rows: int


@dataclass(frozen=True)
class LoadResult:
    source: str
    destination: str
    rows: int
    partition_key: str
