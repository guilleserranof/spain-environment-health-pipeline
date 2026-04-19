from pathlib import Path

from dtc_project import demo
from dtc_project.demo import build_demo_jsonl_files


def test_build_demo_jsonl_files_creates_three_sources(tmp_path) -> None:
    files = build_demo_jsonl_files(tmp_path)

    assert set(files) == {"air_quality", "aemet", "sivira"}
    for file_path in files.values():
        assert tmp_path.joinpath(file_path.split("/")[-1]).exists()


def test_load_demo_data_uses_tmp_output_dir_by_default(monkeypatch) -> None:
    captured: dict[str, Path] = {}

    def fake_build_demo_jsonl_files(output_dir: Path) -> dict[str, str]:
        captured["output_dir"] = output_dir
        return {}

    class FakeLoader:
        def load_jsonl_path(self, source: str, file_path: str) -> str:
            raise AssertionError("no files should be loaded in this test")

    class FakeSettings:
        warehouse_backend = "duckdb"
        duckdb_path = "/tmp/unused.duckdb"

    monkeypatch.setattr(demo, "build_demo_jsonl_files", fake_build_demo_jsonl_files)
    monkeypatch.setattr(demo, "get_warehouse_loader", lambda: FakeLoader())
    monkeypatch.setattr("dtc_project.config.get_settings", lambda: FakeSettings())

    assert demo.load_demo_data(reset_duckdb=False) == []
    assert captured["output_dir"] == Path("/tmp/dtc-demo")
