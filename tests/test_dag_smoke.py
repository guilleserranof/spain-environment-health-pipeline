import pytest


def test_environment_health_dag_imports(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("AIRFLOW_HOME", str(tmp_path / "airflow-home"))
    monkeypatch.setenv("AIRFLOW__LOGGING__BASE_LOG_FOLDER", str(tmp_path / "airflow-home" / "logs"))

    airflow_models = pytest.importorskip("airflow.models")
    DagBag = airflow_models.DagBag

    dag_bag = DagBag(dag_folder="airflow/dags", include_examples=False)
    assert "environment_health_pipeline" in dag_bag.dags
    dag = dag_bag.dags["environment_health_pipeline"]
    assert {"start", "finish", "resolve_run_dates", "extract", "load", "dbt_run", "dbt_test"} <= set(dag.task_dict)
