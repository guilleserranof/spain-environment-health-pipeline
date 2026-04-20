from __future__ import annotations

from datetime import date, datetime, timedelta

from dtc_project.interfaces import ObjectStore, WarehouseLoader
from dtc_project.models import ExtractResult, ExtractionRequest, LoadResult, PersistResult, RunMode
from dtc_project.source_registry import get_source_registry
from dtc_project.storage import get_object_store, persist_partition
from dtc_project.utils import build_partition_metadata, daterange, parse_date, utc_now
from dtc_project.warehouse import get_warehouse_loader


def resolve_dates(mode: RunMode, start_date: str | None = None, end_date: str | None = None) -> list[date]:
    if mode == "daily_incremental":
        return [date.today() - timedelta(days=1)]
    if not start_date or not end_date:
        raise ValueError("start_date and end_date are required for backfill")
    return daterange(parse_date(start_date), parse_date(end_date))


def build_extraction_request(
    source: str, logical_date: date, mode: RunMode, execution_ts: datetime | None = None
) -> ExtractionRequest:
    return ExtractionRequest(
        source=source,
        logical_date=logical_date,
        mode=mode,
        execution_ts=execution_ts or utc_now(),
    )


def extract_partition(request: ExtractionRequest, registry=None) -> ExtractResult:
    sources = registry or get_source_registry()
    extractor = sources[request.source]
    return extractor.extract(request)


def persist_extract_result(result: ExtractResult, store: ObjectStore | None = None, overwrite: bool = False) -> PersistResult:
    active_store = store or get_object_store()
    return persist_partition(active_store, result.metadata, result.records, overwrite=overwrite)


def extract_and_persist(
    source: str,
    logical_date: date,
    mode: RunMode,
    overwrite: bool = False,
    store: ObjectStore | None = None,
    registry=None,
    execution_ts=None,
) -> PersistResult:
    request = build_extraction_request(source, logical_date, mode, execution_ts=execution_ts)
    result = extract_partition(request, registry=registry)
    return persist_extract_result(result, store=store, overwrite=overwrite)


def extract_all_for_date(
    logical_date: date,
    mode: RunMode,
    overwrite: bool = False,
    store: ObjectStore | None = None,
    registry=None,
    execution_ts=None,
) -> list[PersistResult]:
    sources = registry or get_source_registry()
    resolved_execution_ts = execution_ts or utc_now()
    return [
        extract_and_persist(
            source=source_name,
            logical_date=logical_date,
            mode=mode,
            overwrite=overwrite,
            store=store,
            registry=sources,
            execution_ts=resolved_execution_ts,
        )
        for source_name in sources
    ]


def resolve_source_registry(selected_sources: list[str] | None = None, registry=None) -> dict[str, object]:
    sources = registry or get_source_registry()
    if not selected_sources:
        return sources
    missing = [source for source in selected_sources if source not in sources]
    if missing:
        raise ValueError(f"Unknown sources requested: {', '.join(missing)}")
    return {source: sources[source] for source in selected_sources}


def plan_pipeline(
    mode: RunMode,
    start_date: str | None = None,
    end_date: str | None = None,
    selected_sources: list[str] | None = None,
    registry=None,
) -> list[dict]:
    resolved_dates = resolve_dates(mode, start_date, end_date)
    active_registry = resolve_source_registry(selected_sources, registry=registry)
    plans: list[dict] = []
    for logical_date in resolved_dates:
        partitions = [
            build_partition_metadata(source_name, logical_date, extractor.grain).partition_key
            for source_name, extractor in active_registry.items()
        ]
        plans.append(
            {
                "logical_date": logical_date.isoformat(),
                "planned_sources": list(active_registry.keys()),
                "persisted_partitions": partitions,
                "dry_run": True,
                "persisted_rows": 0,
                "loaded_rows": 0,
                "loaded_sources": [],
                "warnings": [],
                "errors": [],
            }
        )
    return plans


def load_all_to_warehouse(
    persisted_results: list[PersistResult], loader: WarehouseLoader | None = None
) -> list[LoadResult]:
    active_loader = loader
    results: list[LoadResult] = []
    for persisted in persisted_results:
        if persisted.already_exists:
            continue
        if persisted.rows == 0:
            if active_loader is None:
                active_loader = get_warehouse_loader()
            active_loader.ensure_bronze_table(persisted.metadata.source)
            continue
        if active_loader is None:
            active_loader = get_warehouse_loader()
        destination = active_loader.load_jsonl_path(persisted.metadata.source, persisted.uri)
        results.append(
            LoadResult(
                source=persisted.metadata.source,
                destination=destination,
                rows=persisted.rows,
                partition_key=persisted.metadata.partition_key,
            )
        )
    return results


def run_pipeline(
    mode: RunMode,
    start_date: str | None = None,
    end_date: str | None = None,
    overwrite: bool = False,
    selected_sources: list[str] | None = None,
    dry_run: bool = False,
    continue_on_error: bool = False,
    store: ObjectStore | None = None,
    loader: WarehouseLoader | None = None,
    registry=None,
    execution_ts=None,
) -> list[dict]:
    if dry_run:
        return plan_pipeline(mode, start_date, end_date, selected_sources=selected_sources, registry=registry)

    resolved_dates = resolve_dates(mode, start_date, end_date)
    shared_registry = resolve_source_registry(selected_sources, registry=registry)
    shared_execution_ts = execution_ts or utc_now()
    results: list[dict] = []

    for logical_date in resolved_dates:
        persisted: list[PersistResult] = []
        warnings: list[dict[str, str]] = []
        errors: list[dict[str, str]] = []
        for source_name in shared_registry:
            try:
                request = build_extraction_request(source_name, logical_date, mode, execution_ts=shared_execution_ts)
                extracted = extract_partition(request, registry=shared_registry)

                if source_name == "sivira" and not extracted.records:
                    warnings.append(
                        {
                            "source": source_name,
                            "message": (
                                f"No SiVIRA rows for partition {extracted.metadata.partition_key}; "
                                "skipping empty JSONL persistence."
                            ),
                        }
                    )
                    continue

                persisted.append(
                    persist_extract_result(
                        extracted,
                        store=store,
                        overwrite=overwrite,
                    )
                )
            except Exception as exc:
                if not continue_on_error:
                    raise
                errors.append({"source": source_name, "message": str(exc)})
        loaded = load_all_to_warehouse(persisted, loader=loader)
        results.append(
            {
                "logical_date": logical_date.isoformat(),
                "persisted_rows": sum(item.rows for item in persisted),
                "loaded_rows": sum(item.rows for item in loaded),
                "loaded_sources": [item.source for item in loaded],
                "planned_sources": list(shared_registry.keys()),
                "persisted_partitions": [item.metadata.partition_key for item in persisted],
                "dry_run": False,
                "warnings": warnings,
                "errors": errors,
            }
        )

    return results
