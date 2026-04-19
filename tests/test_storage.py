from datetime import date

from dtc_project.storage import LocalObjectStore, persist_partition
from dtc_project.utils import build_partition_metadata


def test_local_store_is_idempotent_when_overwrite_disabled(tmp_path) -> None:
    store = LocalObjectStore(tmp_path)
    metadata = build_partition_metadata("air_quality", date(2025, 1, 6), "daily")

    first = persist_partition(store, metadata, [{"hello": "world"}], overwrite=False)
    second = persist_partition(store, metadata, [{"hello": "again"}], overwrite=False)

    assert first.already_exists is False
    assert second.already_exists is True
    assert first.uri == second.uri
