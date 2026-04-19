from __future__ import annotations

import csv
import io
import zipfile
import warnings
from datetime import date

from urllib3.exceptions import InsecureRequestWarning

from dtc_project.config import get_settings
from dtc_project.models import ExtractResult, ExtractionRequest
from dtc_project.utils import build_partition_metadata


MITECO_AIR_PACKAGE_SHOW_URL = "https://catalogo.datosabiertos.miteco.gob.es/catalogo/api/3/action/package_show"
MITECO_AIR_DATASET_ID = "81211574-2aae-4d8a-8222-06bc9f60dbf2"
REQUEST_HEADERS = {"User-Agent": "dtc-project/1.0"}

TOP_CITY_CONFIG = {
    ("28", "079"): {"city": "Madrid", "province": "Madrid"},
    ("08", "019"): {"city": "Barcelona", "province": "Barcelona"},
    ("46", "250"): {"city": "Valencia", "province": "Valencia"},
    ("41", "091"): {"city": "Sevilla", "province": "Sevilla"},
    ("50", "297"): {"city": "Zaragoza", "province": "Zaragoza"},
    ("29", "067"): {"city": "Malaga", "province": "Malaga"},
    ("30", "030"): {"city": "Murcia", "province": "Murcia"},
    ("07", "040"): {"city": "Palma", "province": "Illes Balears"},
    ("35", "016"): {"city": "Las Palmas de Gran Canaria", "province": "Las Palmas"},
    ("48", "020"): {"city": "Bilbao", "province": "Bizkaia"},
}

def _pick_miteco_daily_resource(resources: list[dict], target_year: int) -> dict | None:
    target_name = f"datos diarios {target_year}"
    for resource in resources:
        resource_name = str(resource.get("name", "")).strip().lower()
        if resource_name == target_name:
            return resource
    return None


def _extract_text_payload(content: bytes, resource_format: str, encoding: str = "latin-1") -> str:
    if resource_format == "zip":
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            candidate_names = sorted(
                name
                for name in archive.namelist()
                if not name.endswith("/") and name.lower().endswith((".csv", ".txt"))
            )
            if not candidate_names:
                raise ValueError("Air-quality ZIP resource does not contain a CSV or TXT file")
            with archive.open(candidate_names[0]) as handle:
                return handle.read().decode(encoding)
    return content.decode(encoding)


def fetch_miteco_air_csv(target_year: int, timeout: int = 60) -> str | None:
    import requests

    settings = get_settings()

    def _get(url: str, **kwargs):
        request_kwargs = {
            "timeout": timeout,
            "headers": REQUEST_HEADERS,
            **kwargs,
        }
        if settings.miteco_ca_bundle:
            request_kwargs["verify"] = settings.miteco_ca_bundle
        return requests.get(
            url,
            **request_kwargs,
        )

    try:
        metadata_response = _get(MITECO_AIR_PACKAGE_SHOW_URL, params={"id": MITECO_AIR_DATASET_ID})
    except requests.exceptions.SSLError as exc:
        if not settings.miteco_allow_insecure_tls:
            raise requests.exceptions.SSLError(
                "TLS verification failed for the MITECO catalog. Configure DTC_MITECO_CA_BUNDLE or, as a last resort, set DTC_MITECO_ALLOW_INSECURE_TLS=true."
            ) from exc
        warnings.filterwarnings("ignore", category=InsecureRequestWarning)
        metadata_response = requests.get(
            MITECO_AIR_PACKAGE_SHOW_URL,
            params={"id": MITECO_AIR_DATASET_ID},
            timeout=timeout,
            headers=REQUEST_HEADERS,
            verify=False,
        )
    metadata_response.raise_for_status()
    metadata = metadata_response.json()
    resources = metadata["result"]["resources"]
    resource = _pick_miteco_daily_resource(resources, target_year)
    if resource is None:
        return None
    try:
        response = _get(resource["url"])
    except requests.exceptions.SSLError as exc:
        if not settings.miteco_allow_insecure_tls:
            raise requests.exceptions.SSLError(
                f"TLS verification failed for the MITECO daily file for {target_year}. Configure DTC_MITECO_CA_BUNDLE or, as a last resort, set DTC_MITECO_ALLOW_INSECURE_TLS=true."
            ) from exc
        warnings.filterwarnings("ignore", category=InsecureRequestWarning)
        response = requests.get(
            resource["url"],
            timeout=timeout,
            headers=REQUEST_HEADERS,
            verify=False,
        )
    response.raise_for_status()
    resource_format = str(resource.get("format", "")).lower()
    return _extract_text_payload(response.content, resource_format, encoding="utf-8")


def _to_float(value: str | None) -> float | None:
    if value is None:
        return None
    normalized = str(value).strip().replace(",", ".")
    if not normalized:
        return None
    try:
        return float(normalized)
    except ValueError:
        return None


def _csv_reader(raw_csv: str) -> csv.DictReader:
    sample = raw_csv[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        return csv.DictReader(io.StringIO(raw_csv), dialect=dialect)
    except csv.Error:
        # The validated national daily files are comma-delimited, and some sparse
        # samples are too empty for the sniffer to infer that reliably.
        return csv.DictReader(io.StringIO(raw_csv), delimiter=",")


def parse_miteco_air_csv(raw_csv: str, logical_date: date, execution_ts: str) -> list[dict]:
    reader = _csv_reader(raw_csv)
    day_column = f"d{logical_date.day:02d}"
    records: list[dict] = []

    for row in reader:
        if str(row.get("anno", "")).strip() != str(logical_date.year):
            continue
        if str(row.get("mes", "")).strip() != str(logical_date.month):
            continue

        province_code = str(row.get("provincia", "")).zfill(2)
        municipality_code = str(row.get("municipio", "")).zfill(3)
        city_meta = TOP_CITY_CONFIG.get((province_code, municipality_code))
        if city_meta is None:
            continue

        measurement = _to_float(row.get(day_column))
        if measurement is None:
            continue

        station_code = str(row.get("estacion", "")).zfill(3)
        station_id = f"{province_code}_{municipality_code}_{station_code}"
        sampling_point = row.get("punto muestreo", "") or row.get("punto_muestreo", "") or ""

        records.append(
            {
                "source": "air_quality",
                "data_date": logical_date.isoformat(),
                "execution_date": execution_ts,
                "ingestion_ts": execution_ts,
                "station_id": station_id,
                "station_name": sampling_point or station_id,
                "pollutant": str(row.get("magnitud", "")).zfill(2),
                "daily_avg_value": measurement,
                "daily_max_value": measurement,
                "valid_measurements": 1,
                "station_code": station_code,
                "province_code": province_code,
                "municipality_code": municipality_code,
                "sampling_point": sampling_point,
                "city": city_meta["city"],
                "province": city_meta["province"],
                "source_system": "air_quality",
            }
        )

    return sorted(records, key=lambda item: (item["city"], item["station_id"], item["pollutant"]))


class AirQualityExtractor:
    source_name = "air_quality"
    grain = "daily"

    def __init__(self) -> None:
        self._year_cache: dict[int, str | None] = {}

    def _cached_text(self, target_year: int) -> str | None:
        if target_year not in self._year_cache:
            self._year_cache[target_year] = fetch_miteco_air_csv(target_year)
        return self._year_cache[target_year]

    def extract(self, request: ExtractionRequest) -> ExtractResult:
        target_year = request.logical_date.year
        raw_csv = self._cached_text(target_year)
        records = parse_miteco_air_csv(raw_csv, request.logical_date, request.execution_ts.isoformat()) if raw_csv else []
        metadata = build_partition_metadata(self.source_name, request.logical_date, self.grain)
        return ExtractResult(metadata=metadata, records=records)
