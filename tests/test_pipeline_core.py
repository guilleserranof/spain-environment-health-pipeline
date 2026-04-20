from datetime import date, datetime
from dataclasses import replace

from dtc_project.models import ExtractResult
from dtc_project.pipeline import (
    build_extraction_request,
    extract_all_for_date,
    load_all_to_warehouse,
    run_pipeline,
)
from dtc_project.utils import build_partition_metadata


class FakeExtractor:
    def __init__(self, source_name: str, grain: str = "daily") -> None:
        self.source_name = source_name
        self.grain = grain

    def extract(self, request):
        metadata = build_partition_metadata(self.source_name, request.logical_date, self.grain)
        return ExtractResult(metadata=metadata, records=[{"source": self.source_name, "data_date": request.logical_date.isoformat()}])


class FailingExtractor(FakeExtractor):
    def extract(self, request):
        raise RuntimeError(f"{self.source_name} failed")


class EmptySiviraExtractor(FakeExtractor):
    def __init__(self) -> None:
        super().__init__("sivira", grain="weekly")

    def extract(self, request):
        metadata = build_partition_metadata(self.source_name, request.logical_date, self.grain)
        return ExtractResult(metadata=metadata, records=[])


class FakeStore:
    def __init__(self) -> None:
        self.paths = set()

    def write_jsonl(self, path: str, rows: list[dict], overwrite: bool = False):
        already_exists = path in self.paths
        if not already_exists or overwrite:
            self.paths.add(path)
        return (f"memory://{path}", already_exists and not overwrite)


class FakeLoader:
    def __init__(self) -> None:
        self.loaded = []
        self.ensured = []

    def ensure_bronze_table(self, source: str) -> str:
        self.ensured.append(source)
        return f"warehouse.bronze_{source}"

    def load_jsonl_path(self, source: str, file_path: str) -> str:
        self.loaded.append((source, file_path))
        return f"warehouse.{source}"


class CountingRegistry(dict):
    pass


def test_build_extraction_request_preserves_execution_ts() -> None:
    execution_ts = datetime(2025, 1, 7, 8, 30, 0)

    request = build_extraction_request("aemet", date(2025, 1, 6), "backfill", execution_ts=execution_ts)

    assert request.execution_ts == execution_ts
    assert request.source == "aemet"


def test_extract_all_for_date_persists_all_sources() -> None:
    registry = {
        "air_quality": FakeExtractor("air_quality"),
        "aemet": FakeExtractor("aemet"),
        "sivira": FakeExtractor("sivira", grain="weekly"),
    }
    store = FakeStore()

    execution_ts = datetime(2025, 1, 6, 7, 0, 0)
    persisted = extract_all_for_date(
        date(2025, 1, 6), "backfill", store=store, registry=registry, execution_ts=execution_ts
    )

    assert [item.metadata.source for item in persisted] == ["air_quality", "aemet", "sivira"]
    assert all(item.uri.startswith("memory://") for item in persisted)
    assert len({item.metadata.partition_key for item in persisted}) == 3


def test_load_all_to_warehouse_skips_existing_partitions() -> None:
    registry = {"air_quality": FakeExtractor("air_quality")}
    store = FakeStore()
    loader = FakeLoader()

    first = extract_all_for_date(date(2025, 1, 6), "backfill", store=store, registry=registry)
    second = extract_all_for_date(date(2025, 1, 6), "backfill", store=store, registry=registry)

    loaded_first = load_all_to_warehouse(first, loader=loader)
    loaded_second = load_all_to_warehouse(second, loader=loader)

    assert len(loaded_first) == 1
    assert loaded_first[0].destination == "warehouse.air_quality"
    assert loaded_second == []


def test_load_all_to_warehouse_skips_empty_partitions() -> None:
    registry = {"sivira": FakeExtractor("sivira", grain="weekly")}
    store = FakeStore()
    loader = FakeLoader()

    persisted = extract_all_for_date(date(2025, 1, 6), "backfill", store=store, registry=registry)
    persisted = [replace(persisted[0], rows=0)]

    loaded = load_all_to_warehouse(persisted, loader=loader)

    assert loaded == []
    assert loader.loaded == []
    assert loader.ensured == ["sivira"]


def test_run_pipeline_backfill_reuses_registry_and_summarizes_loads() -> None:
    registry = CountingRegistry(
        {
            "air_quality": FakeExtractor("air_quality"),
            "aemet": FakeExtractor("aemet"),
        }
    )
    store = FakeStore()
    loader = FakeLoader()

    results = run_pipeline(
        mode="backfill",
        start_date="2025-01-06",
        end_date="2025-01-07",
        overwrite=False,
        store=store,
        loader=loader,
        registry=registry,
    )

    assert [item["logical_date"] for item in results] == ["2025-01-06", "2025-01-07"]
    assert results[0]["loaded_sources"] == ["air_quality", "aemet"]
    assert len(loader.loaded) == 4


def test_run_pipeline_can_limit_sources() -> None:
    registry = CountingRegistry(
        {
            "air_quality": FakeExtractor("air_quality"),
            "aemet": FakeExtractor("aemet"),
            "sivira": FakeExtractor("sivira", grain="weekly"),
        }
    )
    store = FakeStore()
    loader = FakeLoader()

    results = run_pipeline(
        mode="backfill",
        start_date="2025-01-06",
        end_date="2025-01-06",
        selected_sources=["aemet", "sivira"],
        store=store,
        loader=loader,
        registry=registry,
    )

    assert results[0]["loaded_sources"] == ["aemet", "sivira"]
    assert len(loader.loaded) == 2


def test_run_pipeline_dry_run_only_reports_partitions() -> None:
    registry = CountingRegistry(
        {
            "air_quality": FakeExtractor("air_quality"),
            "sivira": FakeExtractor("sivira", grain="weekly"),
        }
    )

    results = run_pipeline(
        mode="backfill",
        start_date="2025-01-06",
        end_date="2025-01-06",
        dry_run=True,
        registry=registry,
    )

    assert results[0]["dry_run"] is True
    assert results[0]["loaded_rows"] == 0
    assert results[0]["planned_sources"] == ["air_quality", "sivira"]
    assert len(results[0]["persisted_partitions"]) == 2


def test_run_pipeline_continue_on_error_collects_source_failures() -> None:
    registry = CountingRegistry(
        {
            "air_quality": FakeExtractor("air_quality"),
            "aemet": FailingExtractor("aemet"),
        }
    )
    store = FakeStore()
    loader = FakeLoader()

    results = run_pipeline(
        mode="backfill",
        start_date="2025-01-06",
        end_date="2025-01-06",
        continue_on_error=True,
        store=store,
        loader=loader,
        registry=registry,
    )

    assert results[0]["loaded_sources"] == ["air_quality"]
    assert results[0]["errors"] == [{"source": "aemet", "message": "aemet failed"}]


def test_run_pipeline_skips_empty_sivira_partition_and_emits_warning() -> None:
    registry = CountingRegistry({"sivira": EmptySiviraExtractor()})
    store = FakeStore()
    loader = FakeLoader()

    results = run_pipeline(
        mode="backfill",
        start_date="2025-01-06",
        end_date="2025-01-06",
        store=store,
        loader=loader,
        registry=registry,
    )

    assert results[0]["persisted_rows"] == 0
    assert results[0]["loaded_rows"] == 0
    assert results[0]["persisted_partitions"] == []
    assert results[0]["warnings"] == [
        {
            "source": "sivira",
            "message": "No SiVIRA rows for partition raw/source=sivira/epi_year=2025/epi_week=02/data.jsonl; skipping empty JSONL persistence.",
        }
    ]
