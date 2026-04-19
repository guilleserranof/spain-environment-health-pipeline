from pathlib import Path


def test_bronze_source_schema_switches_between_bigquery_and_local_schemas() -> None:
    sources_yml = Path("airflow/include/dbt/models/bronze/sources.yml").read_text(encoding="utf-8")

    assert "if target.type == 'bigquery' else 'bronze'" in sources_yml
    assert "DTC_BQ_DATASET_BRONZE" in sources_yml
