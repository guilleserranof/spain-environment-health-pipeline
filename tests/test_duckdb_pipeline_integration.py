from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

from dtc_project.models import ExtractResult
from dtc_project.pipeline import run_pipeline
from dtc_project.storage import LocalObjectStore
from dtc_project.utils import build_partition_metadata
from dtc_project.warehouse import DuckDBWarehouse


class EmptySiviraExtractor:
    source_name = "sivira"
    grain = "weekly"

    def extract(self, request):
        metadata = build_partition_metadata(self.source_name, request.logical_date, self.grain)
        return ExtractResult(metadata=metadata, records=[])


class RealisticSiviraExtractor:
    source_name = "sivira"
    grain = "weekly"

    def extract(self, request):
        metadata = build_partition_metadata(self.source_name, request.logical_date, self.grain)
        logical_week = metadata.logical_date
        return ExtractResult(
            metadata=metadata,
            records=[
                {
                    "source": "sivira",
                    "data_date": logical_week.isoformat(),
                    "execution_date": request.execution_ts.isoformat(),
                    "ingestion_ts": request.execution_ts.isoformat(),
                    "epi_year": logical_week.isocalendar().year,
                    "epi_week": logical_week.isocalendar().week,
                    "week_start": logical_week.isoformat(),
                    "geography": "national",
                    "ira_cases": None,
                    "ira_rate": 123.4,
                    "season": "2024-2025",
                    "source_sheet": "tasa_iras_tempo_nac",
                    "rate_metric_name": "tasa_iras_pond",
                }
            ],
        )


def make_duckdb_loader(tmp_path: Path, monkeypatch) -> DuckDBWarehouse:
    duckdb_path = tmp_path / "warehouse.duckdb"
    monkeypatch.setattr(
        "dtc_project.warehouse.get_settings",
        lambda: SimpleNamespace(dataset_name=lambda layer: layer, duckdb_path=str(duckdb_path)),
    )
    return DuckDBWarehouse()


def test_duckdb_pipeline_handles_empty_week_then_real_week_for_sivira(tmp_path, monkeypatch) -> None:
    store = LocalObjectStore(tmp_path / "lake")
    loader = make_duckdb_loader(tmp_path, monkeypatch)

    run_pipeline(
        mode="backfill",
        start_date="2023-01-02",
        end_date="2023-01-02",
        selected_sources=["sivira"],
        store=store,
        loader=loader,
        registry={"sivira": EmptySiviraExtractor()},
        execution_ts=datetime(2025, 1, 6, 10, 0, 0),
    )
    run_pipeline(
        mode="backfill",
        start_date="2025-01-06",
        end_date="2025-01-06",
        selected_sources=["sivira"],
        store=store,
        loader=loader,
        registry={"sivira": RealisticSiviraExtractor()},
        execution_ts=datetime(2025, 1, 6, 10, 0, 0),
    )

    columns = loader.conn.execute(
        """
        select column_name
        from information_schema.columns
        where table_schema = 'bronze' and table_name = 'bronze_sivira'
        order by column_name
        """
    ).fetchall()
    row_count = loader.conn.execute("select count(*) from bronze.bronze_sivira").fetchone()[0]

    assert row_count == 1
    assert [item[0] for item in columns] == [
        "data_date",
        "epi_week",
        "epi_year",
        "execution_date",
        "geography",
        "ingestion_ts",
        "ira_cases",
        "ira_rate",
        "rate_metric_name",
        "season",
        "source",
        "source_sheet",
        "week_start",
    ]
