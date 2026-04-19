from types import SimpleNamespace

import pytest

from dtc_project.config import Settings
from dtc_project.warehouse import get_warehouse_loader


def test_settings_relation_name_for_duckdb() -> None:
    settings = Settings(warehouse_backend="duckdb")

    assert settings.dataset_name("gold") == "gold"
    assert settings.relation_name("gold", "mart_dashboard_tiles") == "gold.mart_dashboard_tiles"


def test_settings_relation_name_for_bigquery() -> None:
    settings = Settings(
        warehouse_backend="bigquery",
        gcp_project_id="demo-project",
        bq_dataset_bronze="bronze_ds",
        bq_dataset_silver="silver_ds",
        bq_dataset_gold="gold_ds",
    )

    assert settings.dataset_name("gold") == "gold_ds"
    assert settings.relation_name("gold", "mart_dashboard_tiles") == "demo-project.gold_ds.mart_dashboard_tiles"


def test_get_warehouse_loader_selects_duckdb(monkeypatch) -> None:
    sentinel = object()
    monkeypatch.setattr("dtc_project.warehouse.get_settings", lambda: SimpleNamespace(warehouse_backend="duckdb"))
    monkeypatch.setattr("dtc_project.warehouse.DuckDBWarehouse", lambda: sentinel)

    assert get_warehouse_loader() is sentinel


def test_get_warehouse_loader_selects_postgres(monkeypatch) -> None:
    sentinel = object()
    monkeypatch.setattr("dtc_project.warehouse.get_settings", lambda: SimpleNamespace(warehouse_backend="postgres"))
    monkeypatch.setattr("dtc_project.warehouse.PostgresWarehouse", lambda: sentinel)

    assert get_warehouse_loader() is sentinel


def test_get_warehouse_loader_rejects_unknown_backend(monkeypatch) -> None:
    monkeypatch.setattr("dtc_project.warehouse.get_settings", lambda: SimpleNamespace(warehouse_backend="sqlite"))

    with pytest.raises(ValueError):
        get_warehouse_loader()
