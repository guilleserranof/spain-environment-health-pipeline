from __future__ import annotations

import subprocess
from pathlib import Path

import pendulum
from airflow.decorators import dag, task
from airflow.models.param import Param
from airflow.operators.empty import EmptyOperator

from dtc_project.pipeline import extract_all_for_date, load_all_to_warehouse, resolve_dates


PROJECT_ROOT = Path("/opt/airflow")
DBT_PROJECT_DIR = PROJECT_ROOT / "include" / "dbt"


def run_dbt_command(*args: str) -> None:
    subprocess.run(
        ["dbt", *args, "--project-dir", str(DBT_PROJECT_DIR), "--profiles-dir", str(DBT_PROJECT_DIR)],
        check=True,
        cwd=PROJECT_ROOT,
    )


@dag(
    dag_id="environment_health_pipeline",
    start_date=pendulum.now("UTC").subtract(days=1),
    schedule="@daily",
    catchup=False,
    params={
        "mode": Param("daily_incremental", enum=["daily_incremental", "backfill"]),
        "start_date": Param("2024-01-01", type="string"),
        "end_date": Param("2024-01-07", type="string"),
        "overwrite": Param(False, type="boolean"),
    },
    tags=["zoomcamp", "environment", "health"],
)
def environment_health_pipeline():
    start = EmptyOperator(task_id="start")
    finish = EmptyOperator(task_id="finish")

    @task
    def resolve_run_dates(**context) -> list[str]:
        params = context["params"]
        run_dates = resolve_dates(params["mode"], params.get("start_date"), params.get("end_date"))
        return [value.isoformat() for value in run_dates]

    @task
    def extract(raw_date: str, **context) -> list[dict]:
        overwrite = context["params"]["overwrite"]
        from dtc_project.utils import parse_date

        return [
            {
                "source": persisted.metadata.source,
                "logical_date": persisted.metadata.logical_date.isoformat(),
                "grain": persisted.metadata.grain,
                "partition_key": persisted.metadata.partition_key,
                "uri": persisted.uri,
                "already_exists": persisted.already_exists,
                "rows": persisted.rows,
            }
            for persisted in extract_all_for_date(
                parse_date(raw_date), context["params"]["mode"], overwrite=overwrite
            )
        ]

    @task
    def load(extract_summaries: list[dict]) -> list[dict]:
        from dtc_project.models import PartitionMetadata, PersistResult
        from dtc_project.utils import parse_date

        persisted = [
            PersistResult(
                metadata=PartitionMetadata(
                    source=item["source"],
                    logical_date=parse_date(item["logical_date"]),
                    partition_key=item["partition_key"],
                    grain=item["grain"],
                ),
                uri=item["uri"],
                already_exists=item["already_exists"],
                rows=item["rows"],
            )
            for item in extract_summaries
        ]
        return [
            {
                "source": result.source,
                "destination": result.destination,
                "rows": result.rows,
                "partition_key": result.partition_key,
            }
            for result in load_all_to_warehouse(persisted)
        ]

    @task
    def dbt_run() -> None:
        run_dbt_command("deps")
        run_dbt_command("run")

    @task
    def dbt_test() -> None:
        run_dbt_command("test")

    run_dates = resolve_run_dates()
    extracted = extract.expand(raw_date=run_dates)
    loaded = load.expand(extract_summaries=extracted)
    transformed = dbt_run()
    quality = dbt_test()

    start >> run_dates >> extracted >> loaded >> transformed >> quality >> finish


environment_health_pipeline()
