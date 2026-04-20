from __future__ import annotations

import json
from pathlib import Path

from dtc_project.config import get_settings
from dtc_project.interfaces import WarehouseLoader


BRONZE_EXPECTED_COLUMNS: dict[str, list[str]] = {
    "air_quality": [
        "source",
        "data_date",
        "execution_date",
        "ingestion_ts",
        "station_id",
        "station_name",
        "pollutant",
        "daily_avg_value",
        "daily_max_value",
        "valid_measurements",
        "station_code",
        "province_code",
        "municipality_code",
        "sampling_point",
        "city",
        "province",
        "source_system",
    ],
    "aemet": [
        "source",
        "data_date",
        "execution_date",
        "ingestion_ts",
        "station_id",
        "station_name",
        "province",
        "mean_temperature_c",
        "min_temperature_c",
        "max_temperature_c",
        "precipitation_mm",
        "wind_speed_ms",
    ],
    "sivira": [
        "source",
        "data_date",
        "execution_date",
        "ingestion_ts",
        "epi_year",
        "epi_week",
        "week_start",
        "geography",
        "ira_cases",
        "ira_rate",
        "season",
        "source_sheet",
        "rate_metric_name",
    ],
}


def _read_jsonl(file_path: str) -> list[dict]:
    with Path(file_path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _bronze_columns(source: str, rows: list[dict]) -> list[str]:
    expected = BRONZE_EXPECTED_COLUMNS.get(source, [])
    observed = sorted({key for row in rows for key in row.keys()})
    return sorted(set(expected).union(observed))


class BigQueryWarehouse(WarehouseLoader):
    def __init__(self) -> None:
        from google.cloud import bigquery

        settings = get_settings()
        self.settings = settings
        self.bigquery = bigquery
        self.client = bigquery.Client(project=settings.gcp_project_id, location=settings.bq_location)

    def ensure_dataset(self, dataset_id: str) -> None:
        dataset_ref = self.bigquery.Dataset(f"{self.settings.gcp_project_id}.{dataset_id}")
        dataset_ref.location = self.settings.bq_location
        self.client.create_dataset(dataset_ref, exists_ok=True)

    def ensure_bronze_table(self, source: str) -> str:
        dataset_id = self.settings.dataset_name("bronze")
        self.ensure_dataset(dataset_id)
        table_id = f"{self.settings.gcp_project_id}.{dataset_id}.bronze_{source}"
        columns = _bronze_columns(source, [])
        schema = [self.bigquery.SchemaField(column, "STRING") for column in columns]
        table = self.bigquery.Table(table_id, schema=schema)
        self.client.create_table(table, exists_ok=True)
        return table_id

    def load_jsonl_path(self, source: str, file_path: str) -> str:
        table_id = self.ensure_bronze_table(source)
        columns = _bronze_columns(source, [])
        schema = [self.bigquery.SchemaField(column, "STRING") for column in columns]
        job_config = self.bigquery.LoadJobConfig(
            source_format=self.bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
            write_disposition=self.bigquery.WriteDisposition.WRITE_APPEND,
            autodetect=False,
            schema=schema,
            ignore_unknown_values=True,
        )
        if file_path.startswith("gs://"):
            job = self.client.load_table_from_uri(file_path, table_id, job_config=job_config)
        else:
            with Path(file_path).open("rb") as handle:
                job = self.client.load_table_from_file(handle, table_id, job_config=job_config)
        job.result()
        return table_id

    def fetch_dataframe(self, relation: str, limit: int = 365) -> pd.DataFrame:
        import pandas as pd

        query = f"select * from `{relation}` order by date desc limit {limit}"
        return self.client.query(query).to_dataframe()


class DuckDBWarehouse(WarehouseLoader):
    def __init__(self) -> None:
        import duckdb

        settings = get_settings()
        self.settings = settings
        self.conn = duckdb.connect(settings.duckdb_path)

    def _ensure_schema(self, schema: str) -> None:
        self.conn.execute(f"create schema if not exists {schema}")

    def _ensure_table(self, source: str, schema: str, table: str, rows: list[dict]) -> None:
        columns = _bronze_columns(source, rows)
        if not columns:
            return
        column_sql = ", ".join(f'"{column}" varchar' for column in columns)
        self.conn.execute(f'create table if not exists {schema}."{table}" ({column_sql})')
        for column in columns:
            self.conn.execute(f'alter table {schema}."{table}" add column if not exists "{column}" varchar')

    def ensure_bronze_table(self, source: str) -> str:
        schema = self.settings.dataset_name("bronze")
        table = f"bronze_{source}"
        self._ensure_schema(schema)
        self._ensure_table(source, schema, table, rows=[])
        return f"{schema}.{table}"

    def load_jsonl_path(self, source: str, file_path: str) -> str:
        rows = _read_jsonl(file_path)
        schema = self.settings.dataset_name("bronze")
        table = f"bronze_{source}"
        self._ensure_schema(schema)
        self._ensure_table(source, schema, table, rows)
        if not rows:
            return f"{schema}.{table}"
        columns = _bronze_columns(source, rows)
        placeholders = ", ".join(["?"] * len(columns))
        quoted_columns = ", ".join(f'"{column}"' for column in columns)
        values = [[None if row.get(column) is None else str(row.get(column)) for column in columns] for row in rows]
        self.conn.executemany(
            f'insert into {schema}."{table}" ({quoted_columns}) values ({placeholders})',
            values,
        )
        return f"{schema}.{table}"

    def fetch_dataframe(self, relation: str, limit: int = 365) -> pd.DataFrame:
        import pandas as pd

        return self.conn.execute(f"select * from {relation} order by date desc limit {limit}").df()


class PostgresWarehouse(WarehouseLoader):
    def __init__(self) -> None:
        import psycopg

        settings = get_settings()
        self.settings = settings
        self.psycopg = psycopg
        self.conn = psycopg.connect(settings.postgres_dsn)

    def _ensure_schema(self, schema: str) -> None:
        with self.conn.cursor() as cursor:
            cursor.execute(f"create schema if not exists {schema}")
        self.conn.commit()

    def reset_schemas(self, schemas: list[str] | None = None) -> None:
        active_schemas = schemas or ["bronze", "silver", "gold"]
        with self.conn.cursor() as cursor:
            for schema in active_schemas:
                cursor.execute(f"drop schema if exists {schema} cascade")
        self.conn.commit()

    def _ensure_table(self, source: str, schema: str, table: str, rows: list[dict]) -> None:
        columns = _bronze_columns(source, rows)
        if not columns:
            return
        column_sql = ", ".join(f'"{column}" text' for column in columns)
        with self.conn.cursor() as cursor:
            cursor.execute(f'create table if not exists {schema}."{table}" ({column_sql})')
            for column in columns:
                cursor.execute(
                    f"alter table {schema}.\"{table}\" add column if not exists \"{column}\" text"
                )
        self.conn.commit()

    def ensure_bronze_table(self, source: str) -> str:
        schema = self.settings.dataset_name("bronze")
        table = f"bronze_{source}"
        self._ensure_schema(schema)
        self._ensure_table(source, schema, table, rows=[])
        return f"{schema}.{table}"

    def load_jsonl_path(self, source: str, file_path: str) -> str:
        rows = _read_jsonl(file_path)
        schema = self.settings.dataset_name("bronze")
        table = f"bronze_{source}"
        self._ensure_schema(schema)
        self._ensure_table(source, schema, table, rows)
        if not rows:
            return f"{schema}.{table}"
        columns = _bronze_columns(source, rows)
        placeholders = ", ".join(["%s"] * len(columns))
        quoted_columns = ", ".join(f'"{column}"' for column in columns)
        values = [[None if row.get(column) is None else str(row.get(column)) for column in columns] for row in rows]
        with self.conn.cursor() as cursor:
            cursor.executemany(
                f'insert into {schema}."{table}" ({quoted_columns}) values ({placeholders})',
                values,
            )
        self.conn.commit()
        return f"{schema}.{table}"

    def fetch_dataframe(self, relation: str, limit: int = 365) -> pd.DataFrame:
        import pandas as pd

        query = f"select * from {relation} order by date desc limit {limit}"
        with self.conn.cursor() as cursor:
            cursor.execute(query)
            rows = cursor.fetchall()
            columns = [item.name for item in cursor.description]
        return pd.DataFrame(rows, columns=columns)


def get_warehouse_loader() -> WarehouseLoader:
    settings = get_settings()
    backend = settings.warehouse_backend.lower()
    if backend == "bigquery":
        return BigQueryWarehouse()
    if backend == "duckdb":
        return DuckDBWarehouse()
    if backend == "postgres":
        return PostgresWarehouse()
    raise ValueError(f"Unsupported warehouse backend: {settings.warehouse_backend}")
