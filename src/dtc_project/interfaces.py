from __future__ import annotations

from typing import Protocol

from dtc_project.models import ExtractResult, ExtractionRequest, PersistResult


class ObjectStore(Protocol):
    def exists(self, path: str) -> bool:
        ...

    def write_jsonl(self, path: str, rows: list[dict], overwrite: bool = False) -> PersistResult | tuple[str, bool]:
        ...


class WarehouseLoader(Protocol):
    def ensure_bronze_table(self, source: str) -> str:
        ...

    def load_jsonl_path(self, source: str, file_path: str) -> str:
        ...

    def fetch_dataframe(self, relation: str, limit: int = 365):
        ...


class SourceExtractor(Protocol):
    source_name: str
    grain: str

    def extract(self, request: ExtractionRequest) -> ExtractResult:
        ...
