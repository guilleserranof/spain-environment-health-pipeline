from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

from dtc_project.demo import load_demo_data
from dtc_project.extractors.sivira import fetch_sivira_workbook, inspect_sivira_workbook
from dtc_project.pipeline import run_pipeline
from dtc_project.utils import parse_date


PROJECT_ROOT = Path("/opt/airflow")
DBT_PROJECT_DIR = PROJECT_ROOT / "include" / "dbt"
DBT_RUNTIME_PROJECT_DIR = Path("/tmp/dbt/project")


def prepare_runtime_dbt_project() -> Path:
    """Copy dbt project to a writable runtime location under /tmp."""
    if DBT_RUNTIME_PROJECT_DIR.exists():
        shutil.rmtree(DBT_RUNTIME_PROJECT_DIR)
    shutil.copytree(
        DBT_PROJECT_DIR,
        DBT_RUNTIME_PROJECT_DIR,
        ignore=shutil.ignore_patterns("target", "dbt_packages", "logs", "package-lock.yml", "__pycache__"),
    )
    return DBT_RUNTIME_PROJECT_DIR


def run_dbt_command(*args: str) -> int:
    runtime_project_dir = prepare_runtime_dbt_project()
    env = os.environ.copy()
    env["DBT_LOG_PATH"] = "/tmp/dbt/logs"
    env["DBT_TARGET_PATH"] = "/tmp/dbt/target"
    env["DBT_PACKAGES_INSTALL_PATH"] = "/tmp/dbt/dbt_packages"
    completed = subprocess.run(
        [
            "dbt",
            *args,
            "--project-dir",
            str(runtime_project_dir),
            "--profiles-dir",
            str(DBT_PROJECT_DIR),
            "--log-path",
            "/tmp/dbt/logs",
        ],
        check=False,
        cwd=PROJECT_ROOT,
        env=env,
    )
    return completed.returncode


def run_streamlit() -> int:
    completed = subprocess.run(
        ["streamlit", "run", "dashboard/app.py", "--server.port=8501", "--server.address=0.0.0.0"],
        check=False,
        cwd=PROJECT_ROOT,
    )
    return completed.returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dtc-project")
    subparsers = parser.add_subparsers(dest="command", required=True)

    demo_load = subparsers.add_parser("demo-load", help="Load demo bronze data into the configured warehouse.")
    demo_load.add_argument("--no-reset", action="store_true", help="Do not reset the demo warehouse state first.")

    ingest = subparsers.add_parser("ingest", help="Run real extraction and warehouse loading.")
    ingest.add_argument("--mode", choices=["daily_incremental", "backfill"], default="daily_incremental")
    ingest.add_argument("--start-date", dest="start_date")
    ingest.add_argument("--end-date", dest="end_date")
    ingest.add_argument("--sources", help="Comma-separated subset of sources to run, e.g. air_quality,aemet.")
    ingest.add_argument("--dry-run", action="store_true", help="Plan partitions without extracting or loading data.")
    ingest.add_argument("--continue-on-error", action="store_true", help="Continue processing remaining sources if one fails.")
    ingest.add_argument("--overwrite", action="store_true", help="Overwrite already persisted partitions.")
    ingest.add_argument("--run-dbt", action="store_true", help="Run dbt deps, run, and test after loading.")

    inspect_sivira = subparsers.add_parser("inspect-sivira", help="Inspect the real SiVIRA workbook for a given date.")
    inspect_sivira.add_argument("--date", required=True, help="Any date in the epidemiological week to inspect.")
    inspect_sivira.add_argument("--preview-rows", type=int, default=3, help="Number of example rows to print per sheet.")

    subparsers.add_parser("dbt-deps", help="Install dbt packages.")
    subparsers.add_parser("dbt-run", help="Run dbt models.")
    subparsers.add_parser("dbt-test", help="Run dbt tests.")
    subparsers.add_parser("dashboard", help="Run the Streamlit dashboard.")
    return parser


def main_for_args(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "ingest":
        selected_sources = [value.strip() for value in args.sources.split(",") if value.strip()] if args.sources else None
        summaries = run_pipeline(
            mode=args.mode,
            start_date=args.start_date,
            end_date=args.end_date,
            overwrite=args.overwrite,
            selected_sources=selected_sources,
            dry_run=args.dry_run,
            continue_on_error=args.continue_on_error,
        )
        print(json.dumps(summaries, indent=2))
        if args.run_dbt and not args.dry_run:
            for command in ("deps", "run", "test"):
                result = run_dbt_command(command)
                if result != 0:
                    return result
        return 0
    if args.command == "inspect-sivira":
        workbook = fetch_sivira_workbook(parse_date(args.date))
        print(json.dumps(inspect_sivira_workbook(workbook, preview_rows=args.preview_rows), indent=2, ensure_ascii=False))
        return 0
    if args.command == "demo-load":
        print(load_demo_data(reset_duckdb=not args.no_reset))
        return 0
    if args.command == "dbt-deps":
        return run_dbt_command("deps")
    if args.command == "dbt-run":
        deps_result = run_dbt_command("deps")
        if deps_result != 0:
            return deps_result
        return run_dbt_command("run")
    if args.command == "dbt-test":
        deps_result = run_dbt_command("deps")
        if deps_result != 0:
            return deps_result
        return run_dbt_command("test")
    if args.command == "dashboard":
        return run_streamlit()
    parser.print_help()
    return 1


def main() -> int:
    return main_for_args()


if __name__ == "__main__":
    raise SystemExit(main())
