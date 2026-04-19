from types import SimpleNamespace

from dtc_project.warehouse import PostgresWarehouse


class FakeCursor:
    def __init__(self, connection) -> None:
        self.connection = connection
        self.description = [SimpleNamespace(name="date"), SimpleNamespace(name="value")]

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql, params=None) -> None:
        self.connection.executed.append((sql, params))

    def executemany(self, sql, params_seq) -> None:
        self.connection.executemany_calls.append((sql, list(params_seq)))

    def fetchall(self):
        return [("2025-01-06", "10")]


class FakeConnection:
    def __init__(self) -> None:
        self.executed = []
        self.executemany_calls = []
        self.commits = 0

    def cursor(self):
        return FakeCursor(self)

    def commit(self) -> None:
        self.commits += 1


def make_postgres_warehouse(fake_connection: FakeConnection) -> PostgresWarehouse:
    warehouse = PostgresWarehouse.__new__(PostgresWarehouse)
    warehouse.settings = SimpleNamespace(dataset_name=lambda layer: layer)
    warehouse.conn = fake_connection
    return warehouse


def test_postgres_load_jsonl_path_creates_schema_table_and_inserts(monkeypatch, tmp_path) -> None:
    fake_connection = FakeConnection()
    warehouse = make_postgres_warehouse(fake_connection)
    jsonl_path = tmp_path / "aemet.jsonl"
    jsonl_path.write_text('{"data_date":"2025-01-06","station_id":"3195","mean_temperature_c":"8.5"}\n', encoding="utf-8")

    destination = warehouse.load_jsonl_path("aemet", str(jsonl_path))

    assert destination == "bronze.bronze_aemet"
    executed_sql = " ".join(sql for sql, _ in fake_connection.executed)
    assert "create schema if not exists bronze" in executed_sql
    assert 'create table if not exists bronze."bronze_aemet"' in executed_sql
    assert fake_connection.executemany_calls
    insert_sql, inserted_values = fake_connection.executemany_calls[0]
    assert 'insert into bronze."bronze_aemet"' in insert_sql
    assert '"data_date"' in insert_sql
    assert '"mean_temperature_c"' in insert_sql
    assert '"station_id"' in insert_sql
    assert inserted_values == [[
        "2025-01-06",
        None,
        None,
        None,
        "8.5",
        None,
        None,
        None,
        None,
        "3195",
        None,
        None,
    ]]


def test_postgres_reset_schemas_drops_expected_layers() -> None:
    fake_connection = FakeConnection()
    warehouse = make_postgres_warehouse(fake_connection)

    warehouse.reset_schemas()

    executed_sql = [sql for sql, _ in fake_connection.executed]
    assert executed_sql == [
        "drop schema if exists bronze cascade",
        "drop schema if exists silver cascade",
        "drop schema if exists gold cascade",
    ]


def test_postgres_fetch_dataframe_returns_dataframe() -> None:
    fake_connection = FakeConnection()
    warehouse = make_postgres_warehouse(fake_connection)

    dataframe = warehouse.fetch_dataframe("gold.mart_dashboard_tiles", limit=10)

    assert list(dataframe.columns) == ["date", "value"]
    assert dataframe.iloc[0]["date"] == "2025-01-06"
