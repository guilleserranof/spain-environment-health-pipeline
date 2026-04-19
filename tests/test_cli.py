from pathlib import Path

import dtc_project.cli as cli
from dtc_project.cli import build_parser


def test_cli_parses_demo_load_and_dbt_commands() -> None:
    parser = build_parser()

    demo_args = parser.parse_args(["demo-load"])
    dbt_args = parser.parse_args(["dbt-run"])
    ingest_args = parser.parse_args(
        [
            "ingest",
            "--mode",
            "backfill",
            "--start-date",
            "2025-01-01",
            "--end-date",
            "2025-01-02",
            "--sources",
            "aemet,sivira",
            "--dry-run",
            "--continue-on-error",
        ]
    )

    assert demo_args.command == "demo-load"
    assert demo_args.no_reset is False
    assert dbt_args.command == "dbt-run"
    assert ingest_args.command == "ingest"
    assert ingest_args.mode == "backfill"
    assert ingest_args.start_date == "2025-01-01"
    assert ingest_args.end_date == "2025-01-02"
    assert ingest_args.sources == "aemet,sivira"
    assert ingest_args.dry_run is True
    assert ingest_args.continue_on_error is True


def test_run_dbt_command_uses_tmp_paths(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class CompletedProcess:
        returncode = 0

    def fake_run(command, check, cwd, env):
        captured["command"] = command
        captured["check"] = check
        captured["cwd"] = cwd
        captured["env"] = env
        return CompletedProcess()

    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    monkeypatch.setattr(cli, "DBT_PROJECT_DIR", Path("airflow/include/dbt").resolve())
    monkeypatch.setattr(cli, "DBT_RUNTIME_PROJECT_DIR", Path("/tmp/dtc-project-test-dbt-project"))

    result = cli.run_dbt_command("run")

    assert result == 0
    assert captured["cwd"] == cli.PROJECT_ROOT
    assert "--log-path" in captured["command"]
    assert "/tmp/dbt/logs" in captured["command"]
    assert "--target-path" not in captured["command"]
    assert captured["env"]["DBT_LOG_PATH"] == "/tmp/dbt/logs"
    assert captured["env"]["DBT_TARGET_PATH"] == "/tmp/dbt/target"
    assert captured["env"]["DBT_PACKAGES_INSTALL_PATH"] == "/tmp/dbt/dbt_packages"


def test_cli_ingest_runs_pipeline_and_optionally_dbt(monkeypatch, capsys) -> None:
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        cli,
        "run_pipeline",
        lambda **kwargs: captured.update(kwargs)
        or [{"logical_date": "2025-01-01", "persisted_rows": 3, "loaded_rows": 3, "loaded_sources": ["aemet"]}],
    )
    dbt_calls: list[tuple[str, ...]] = []
    monkeypatch.setattr(cli, "run_dbt_command", lambda *args: dbt_calls.append(args) or 0)

    result = cli.main_for_args(
        [
            "ingest",
            "--mode",
            "backfill",
            "--start-date",
            "2025-01-01",
            "--end-date",
            "2025-01-01",
            "--sources",
            "aemet,sivira",
            "--continue-on-error",
            "--run-dbt",
        ]
    )

    stdout = capsys.readouterr().out
    assert result == 0
    assert "2025-01-01" in stdout
    assert captured["selected_sources"] == ["aemet", "sivira"]
    assert captured["continue_on_error"] is True
    assert dbt_calls == [("deps",), ("run",), ("test",)]


def test_cli_inspect_sivira_prints_workbook_summary(monkeypatch, capsys) -> None:
    monkeypatch.setattr(cli, "fetch_sivira_workbook", lambda _: b"dummy")
    monkeypatch.setattr(
        cli,
        "inspect_sivira_workbook",
        lambda raw_xlsx, preview_rows: [{"sheet_name": "example", "header": ["ano_semana"], "preview_rows": []}],
    )

    result = cli.main_for_args(["inspect-sivira", "--date", "2025-01-06", "--preview-rows", "1"])

    stdout = capsys.readouterr().out
    assert result == 0
    assert '"sheet_name": "example"' in stdout


def test_cli_dbt_run_executes_deps_before_run(monkeypatch) -> None:
    calls: list[tuple[str, ...]] = []
    monkeypatch.setattr(cli, "run_dbt_command", lambda *args: calls.append(args) or 0)

    result = cli.main_for_args(["dbt-run"])

    assert result == 0
    assert calls == [("deps",), ("run",)]
