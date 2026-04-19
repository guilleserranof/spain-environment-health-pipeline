from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from dtc_project.config import get_settings
from dtc_project.models import PartitionMetadata, PersistResult


@dataclass(frozen=True)
class StoredObject:
    uri: str
    already_exists: bool


class ObjectStore:
    def exists(self, path: str) -> bool:
        raise NotImplementedError

    def write_jsonl(self, path: str, rows: list[dict], overwrite: bool = False) -> StoredObject:
        raise NotImplementedError


class LocalObjectStore(ObjectStore):
    def __init__(self, root: Path) -> None:
        self.root = root

    def exists(self, path: str) -> bool:
        return (self.root / path).exists()

    def write_jsonl(self, path: str, rows: list[dict], overwrite: bool = False) -> StoredObject:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        already_exists = target.exists()
        if already_exists and not overwrite:
            return StoredObject(uri=str(target), already_exists=True)
        with target.open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=True) + "\n")
        return StoredObject(uri=str(target), already_exists=False)


class GCSObjectStore(ObjectStore):
    def __init__(self, bucket_name: str) -> None:
        from google.cloud import storage

        self.bucket_name = bucket_name
        self.client = storage.Client()
        self.bucket = self.client.bucket(bucket_name)

    def exists(self, path: str) -> bool:
        return self.bucket.blob(path).exists(self.client)

    def write_jsonl(self, path: str, rows: list[dict], overwrite: bool = False) -> StoredObject:
        blob = self.bucket.blob(path)
        already_exists = blob.exists(self.client)
        if already_exists and not overwrite:
            return StoredObject(uri=f"gs://{self.bucket_name}/{path}", already_exists=True)
        payload = "".join(json.dumps(row, ensure_ascii=True) + "\n" for row in rows)
        blob.upload_from_string(payload, content_type="application/json")
        return StoredObject(uri=f"gs://{self.bucket_name}/{path}", already_exists=False)


def get_object_store() -> ObjectStore:
    settings = get_settings()
    if settings.storage_backend.lower() == "gcs":
        return GCSObjectStore(settings.gcs_bucket)
    return LocalObjectStore(settings.local_lake_path)


def persist_partition(
    store: ObjectStore, metadata: PartitionMetadata, rows: list[dict], overwrite: bool = False
) -> PersistResult:
    stored = store.write_jsonl(metadata.partition_key, rows, overwrite=overwrite)
    if isinstance(stored, StoredObject):
        return PersistResult(
            metadata=metadata,
            uri=stored.uri,
            already_exists=stored.already_exists,
            rows=len(rows),
        )
    uri, already_exists = stored
    return PersistResult(metadata=metadata, uri=uri, already_exists=already_exists, rows=len(rows))
