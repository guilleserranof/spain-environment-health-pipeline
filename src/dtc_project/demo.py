from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

from dtc_project.extractors.aemet import parse_aemet_payload
from dtc_project.extractors.air_quality import parse_miteco_air_csv
from dtc_project.extractors.sivira import parse_sivira_csv
from dtc_project.warehouse import get_warehouse_loader


FIXTURES_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures"


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")


def build_demo_jsonl_files(output_dir: Path) -> dict[str, str]:
    execution_ts = datetime(2025, 1, 6, 10, 0, 0).isoformat()
    air_quality_rows = parse_miteco_air_csv(
        (FIXTURES_DIR / "air_quality_daily_sample.csv").read_text(encoding="utf-8"),
        date(2025, 1, 6),
        execution_ts,
    )
    aemet_rows = parse_aemet_payload(
        json.loads((FIXTURES_DIR / "aemet_payload.json").read_text(encoding="utf-8")),
        date(2025, 1, 6),
        execution_ts,
    )
    sivira_rows = parse_sivira_csv(
        (FIXTURES_DIR / "sivira_sample.csv").read_text(encoding="utf-8"),
        date(2025, 1, 8),
        execution_ts,
    )
    mapping = {
        "air_quality": air_quality_rows,
        "aemet": aemet_rows,
        "sivira": sivira_rows,
    }
    result: dict[str, str] = {}
    for source, rows in mapping.items():
        target = output_dir / f"{source}.jsonl"
        _write_jsonl(target, rows)
        result[source] = str(target)
    return result


def load_demo_data(output_dir: Path | None = None, reset_duckdb: bool = True) -> list[str]:
    from dtc_project.config import get_settings

    settings = get_settings()
    if reset_duckdb and settings.warehouse_backend == "duckdb":
        duckdb_path = Path(settings.duckdb_path)
        if duckdb_path.exists():
            duckdb_path.unlink()
    loader = get_warehouse_loader()
    if settings.warehouse_backend == "postgres" and hasattr(loader, "reset_schemas"):
        loader.reset_schemas(["bronze", "silver", "gold"])
    active_output_dir = output_dir or Path("/tmp/dtc-demo")
    files = build_demo_jsonl_files(active_output_dir)
    destinations = []
    for source, file_path in files.items():
        destinations.append(loader.load_jsonl_path(source, file_path))
    return destinations
