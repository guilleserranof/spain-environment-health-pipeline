from __future__ import annotations

from datetime import date
import time
from urllib.parse import urlsplit

from dtc_project.config import get_settings
from dtc_project.models import ExtractResult, ExtractionRequest
from dtc_project.utils import build_partition_metadata


AEMET_METADATA_ENDPOINT = (
    "https://opendata.aemet.es/opendata/api/valores/climatologicos/diarios/datos/"
    "fechaini/{start}T00:00:00UTC/fechafin/{end}T23:59:59UTC/todasestaciones"
)
AEMET_MAX_ATTEMPTS = 4
AEMET_BACKOFF_SECONDS = 1.0


def _safe_url(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}{parts.path}"


def _retry_delay_seconds(response, attempt: int) -> float:
    if response is not None:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return max(float(retry_after), 0.0)
            except ValueError:
                pass
    return AEMET_BACKOFF_SECONDS * (2 ** (attempt - 1))


def _aemet_get_json(url: str, *, params: dict | None = None, timeout: int = 60):
    import requests

    for attempt in range(1, AEMET_MAX_ATTEMPTS + 1):
        try:
            response = requests.get(url, params=params, timeout=timeout)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as exc:
            response = exc.response
            status_code = response.status_code if response is not None else None
            retryable = status_code in {429, 500, 502, 503, 504}
            if retryable and attempt < AEMET_MAX_ATTEMPTS:
                time.sleep(_retry_delay_seconds(response, attempt))
                continue
            if status_code == 429:
                raise RuntimeError(
                    f"AEMET rate limit exceeded after {AEMET_MAX_ATTEMPTS} attempts for {_safe_url(url)}"
                ) from exc
            raise RuntimeError(f"AEMET request failed with HTTP {status_code} for {_safe_url(url)}") from exc
        except requests.exceptions.RequestException as exc:
            if attempt < AEMET_MAX_ATTEMPTS:
                time.sleep(AEMET_BACKOFF_SECONDS * (2 ** (attempt - 1)))
                continue
            raise RuntimeError(f"AEMET request failed for {_safe_url(url)}: {exc.__class__.__name__}") from exc


def fetch_aemet_metadata(data_date: date, timeout: int = 60) -> dict:
    settings = get_settings()
    if not settings.aemet_api_key or settings.aemet_api_key == "replace-me":
        raise ValueError("DTC_AEMET_API_KEY is not configured")
    url = AEMET_METADATA_ENDPOINT.format(start=data_date.isoformat(), end=data_date.isoformat())
    return _aemet_get_json(url, params={"api_key": settings.aemet_api_key}, timeout=timeout)


def fetch_aemet_payload(download_url: str, timeout: int = 60) -> list[dict]:
    return _aemet_get_json(download_url, timeout=timeout)


def _num(value: str | None) -> float | None:
    if value is None:
        return None
    normalized = str(value).strip().replace(",", ".")
    if normalized in {"", "Ip", "/"}:
        return None
    try:
        return float(normalized)
    except ValueError:
        return None


def parse_aemet_payload(payload: list[dict], logical_date: date, execution_ts: str) -> list[dict]:
    records: list[dict] = []
    for row in payload:
        if row.get("fecha") != logical_date.isoformat():
            continue
        records.append(
            {
                "source": "aemet",
                "data_date": logical_date.isoformat(),
                "execution_date": execution_ts,
                "ingestion_ts": execution_ts,
                "station_id": row.get("indicativo", ""),
                "station_name": row.get("nombre", ""),
                "province": row.get("provincia", ""),
                "mean_temperature_c": _num(row.get("tmed")),
                "min_temperature_c": _num(row.get("tmin")),
                "max_temperature_c": _num(row.get("tmax")),
                "precipitation_mm": _num(row.get("prec")),
                "wind_speed_ms": _num(row.get("velmedia")),
            }
        )
    return sorted(records, key=lambda item: item["station_id"])


class AemetExtractor:
    source_name = "aemet"
    grain = "daily"

    def extract(self, request: ExtractionRequest) -> ExtractResult:
        metadata = fetch_aemet_metadata(request.logical_date)
        download_url = metadata["datos"]
        try:
            payload = fetch_aemet_payload(download_url)
        except RuntimeError as exc:
            # AEMET temporary signed links under /opendata/sh/ can intermittently
            # fail even when metadata lookup succeeds. Refresh metadata once to get
            # a new download URL before giving up.
            if "/opendata/sh/" not in str(exc):
                raise
            refreshed_metadata = fetch_aemet_metadata(request.logical_date)
            refreshed_download_url = refreshed_metadata["datos"]
            payload = fetch_aemet_payload(refreshed_download_url)
        records = parse_aemet_payload(payload, request.logical_date, request.execution_ts.isoformat())
        partition = build_partition_metadata(self.source_name, request.logical_date, self.grain)
        return ExtractResult(metadata=partition, records=records)
