from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    runtime_mode: str = os.getenv("DTC_RUNTIME_MODE", "local")
    cloud_provider: str = os.getenv("DTC_CLOUD_PROVIDER", "gcp")
    storage_backend: str = os.getenv("DTC_STORAGE_BACKEND", "local")
    warehouse_backend: str = os.getenv("DTC_WAREHOUSE_BACKEND", "bigquery")
    local_lake_path: Path = Path(os.getenv("DTC_LOCAL_LAKE_PATH", "./data/lake"))
    duckdb_path: str = os.getenv("DTC_DUCKDB_PATH", "./data/warehouse.duckdb")
    postgres_dsn: str = os.getenv(
        "DTC_POSTGRES_DSN", "postgresql://postgres:postgres@localhost:5432/dtc_project"
    )
    gcp_project_id: str = os.getenv("DTC_GCP_PROJECT_ID", "")
    gcs_bucket: str = os.getenv("DTC_GCS_BUCKET", "")
    bq_dataset_bronze: str = os.getenv("DTC_BQ_DATASET_BRONZE", "environment_health_bronze")
    bq_dataset_silver: str = os.getenv("DTC_BQ_DATASET_SILVER", "environment_health_silver")
    bq_dataset_gold: str = os.getenv("DTC_BQ_DATASET_GOLD", "environment_health_gold")
    bq_location: str = os.getenv("DTC_BQ_LOCATION", "EU")
    aemet_api_key: str = os.getenv("DTC_AEMET_API_KEY", "")
    miteco_ca_bundle: str = os.getenv("DTC_MITECO_CA_BUNDLE", "")
    miteco_allow_insecure_tls: bool = os.getenv("DTC_MITECO_ALLOW_INSECURE_TLS", "false").lower() == "true"

    def dataset_name(self, layer: str) -> str:
        mapping = {
            "bronze": self.bq_dataset_bronze if self.warehouse_backend == "bigquery" else "bronze",
            "silver": self.bq_dataset_silver if self.warehouse_backend == "bigquery" else "silver",
            "gold": self.bq_dataset_gold if self.warehouse_backend == "bigquery" else "gold",
        }
        return mapping[layer]

    def relation_name(self, layer: str, model_name: str) -> str:
        if self.warehouse_backend == "bigquery" and self.gcp_project_id:
            return f"{self.gcp_project_id}.{self.dataset_name(layer)}.{model_name}"
        return f"{self.dataset_name(layer)}.{model_name}"


def get_settings() -> Settings:
    return Settings()
