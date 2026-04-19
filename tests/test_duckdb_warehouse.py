from types import SimpleNamespace

from dtc_project.warehouse import DuckDBWarehouse


class FakeDuckDBConnection:
    def __init__(self) -> None:
        self.executed: list[tuple[str, list[str] | None]] = []
        self.executemany_calls: list[tuple[str, list[list[str | None]]]] = []

    def execute(self, sql: str, params=None):
        recorded_params = None if params is None else list(params)
        self.executed.append((sql, recorded_params))
        return self

    def executemany(self, sql: str, params_seq) -> None:
        self.executemany_calls.append((sql, [list(params) for params in params_seq]))


def make_duckdb_warehouse(fake_connection: FakeDuckDBConnection) -> DuckDBWarehouse:
    warehouse = DuckDBWarehouse.__new__(DuckDBWarehouse)
    warehouse.settings = SimpleNamespace(dataset_name=lambda layer: layer)
    warehouse.conn = fake_connection
    return warehouse


def test_duckdb_load_jsonl_path_creates_schema_table_and_inserts_rows(tmp_path) -> None:
    fake_connection = FakeDuckDBConnection()
    warehouse = make_duckdb_warehouse(fake_connection)
    jsonl_path = tmp_path / "air_quality.jsonl"
    jsonl_path.write_text('{"data_date":"2025-01-06","station_id":"28_079_004"}\n', encoding="utf-8")

    destination = warehouse.load_jsonl_path("air_quality", str(jsonl_path))

    assert destination == "bronze.bronze_air_quality"
    executed_sql = [sql for sql, _ in fake_connection.executed]
    assert executed_sql[0] == "create schema if not exists bronze"
    assert executed_sql[1].startswith('create table if not exists bronze."bronze_air_quality" (')
    assert 'alter table bronze."bronze_air_quality" add column if not exists "data_date" varchar' in executed_sql
    assert 'alter table bronze."bronze_air_quality" add column if not exists "station_id" varchar' in executed_sql
    assert 'alter table bronze."bronze_air_quality" add column if not exists "source_system" varchar' in executed_sql
    insert_sql, inserted_rows = fake_connection.executemany_calls[0]
    assert 'insert into bronze."bronze_air_quality"' in insert_sql
    assert '"data_date"' in insert_sql
    assert '"station_id"' in insert_sql
    assert inserted_rows == [[
        None,
        None,
        None,
        "2025-01-06",
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        "28_079_004",
        None,
        None,
    ]]


def test_duckdb_load_jsonl_path_returns_without_mutation_for_empty_file(tmp_path) -> None:
    fake_connection = FakeDuckDBConnection()
    warehouse = make_duckdb_warehouse(fake_connection)
    jsonl_path = tmp_path / "sivira.jsonl"
    jsonl_path.write_text("", encoding="utf-8")

    destination = warehouse.load_jsonl_path("sivira", str(jsonl_path))

    assert destination == "bronze.bronze_sivira"
    executed_sql = [sql for sql, _ in fake_connection.executed]
    assert executed_sql[0] == "create schema if not exists bronze"
    assert executed_sql[1].startswith('create table if not exists bronze."bronze_sivira" (')
    assert 'alter table bronze."bronze_sivira" add column if not exists "geography" varchar' in executed_sql
    assert fake_connection.executemany_calls == []
