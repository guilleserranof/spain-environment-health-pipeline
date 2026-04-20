from __future__ import annotations

import csv
import io
import zipfile
import warnings
from datetime import date
import re
import unicodedata

from urllib3.exceptions import InsecureRequestWarning

from dtc_project.config import get_settings
from dtc_project.models import ExtractResult, ExtractionRequest
from dtc_project.utils import build_partition_metadata


MADRID_AIR_PACKAGE_SHOW_URL = "https://datos.madrid.es/api/3/action/package_show"
MADRID_AIR_DATASET_ID = "201410-0-calidad-aire-diario"
BARCELONA_AIR_PACKAGE_SHOW_URL = "https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show"
BARCELONA_AIR_DATASET_ID = "0582a266-ea06-4cc5-a219-913b22484e40"
ANDALUCIA_AIR_DAILY_BASE_URL = "https://www.juntadeandalucia.es/medioambiente/atmosfera/informes_siva/cuantitativo"
ANDALUCIA_PROVINCE_CODES = ("AL", "CA", "CO", "GR", "HU", "JA", "MA", "SE")
EUSKADI_AIR_DATASET_BASE_URL = "https://opendata.euskadi.eus/contenidos/ds_informes_estudios/calidad_aire_{year}/es_def/adjuntos"
MURCIA_AIR_DAILY_URL = "https://sinqlair.carm.es/calidadaire/obtener_datos.aspx"
MURCIA_STATIONS = (
    "Alcantarilla",
    "Aljorra",
    "Alumbres",
    "Caravaca",
    "Jumilla",
    "Lorca",
    "Molina de Segura",
    "Mompeán",
    "Ronda Sur",
    "San Basilio",
    "Valle de Escombreras",
)
ASTURIAS_GIJON_CURRENT_CSV_URL = "https://opendata.gijon.es/descargar.php?id=875&tipo=CSV"
VALENCIA_STATION_CSVS: dict[str, dict[str, str]] = {
    "1A": {
        "station_name": "Universidad Politecnica",
        "url": "https://mapas.valencia.es/WebsMunicipales/uploads/atmosferica/1A.csv",
    },
    "3A": {
        "station_name": "Moli del Sol",
        "url": "https://mapas.valencia.es/WebsMunicipales/uploads/atmosferica/3A.csv",
    },
    "4A": {
        "station_name": "Pista de Silla",
        "url": "https://mapas.valencia.es/WebsMunicipales/uploads/atmosferica/4A.csv",
    },
    "5A": {
        "station_name": "Vivers",
        "url": "https://mapas.valencia.es/WebsMunicipales/uploads/atmosferica/5A.csv",
    },
    "6A": {
        "station_name": "Avda. Francia",
        "url": "https://mapas.valencia.es/WebsMunicipales/uploads/atmosferica/6A.csv",
    },
    "7A": {
        "station_name": "Bulevar Sur",
        "url": "https://mapas.valencia.es/WebsMunicipales/uploads/atmosferica/7A.csv",
    },
    "8A": {
        "station_name": "Centro",
        "url": "https://mapas.valencia.es/WebsMunicipales/uploads/atmosferica/8A.csv",
    },
}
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


def _normalize_label(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    no_accents = "".join(char for char in normalized if not unicodedata.combining(char))
    return no_accents.lower().replace("_", " ").strip()


def _pick_madrid_daily_resource(resources: list[dict], target_year: int) -> dict | None:
    year_token = str(target_year)

    # Madrid resources use labels like:
    # - "Desde 2025" for current rolling data
    # - "2024", "2023", etc. for previous years
    scored: list[tuple[int, dict]] = []
    for resource in resources:
        searchable = " ".join(
            [
                _normalize_label(str(resource.get("name", ""))),
                _normalize_label(str(resource.get("description", ""))),
                _normalize_label(str(resource.get("title", ""))),
                _normalize_label(str(resource.get("url", ""))),
            ]
        )
        fmt = str(resource.get("format", "")).lower()
        if fmt not in {"csv", "zip", "txt"}:
            continue

        score = 0
        if year_token in searchable:
            score += 5
        if target_year >= 2025 and "desde 2025" in searchable:
            score += 4
        if "calidad" in searchable and "aire" in searchable:
            score += 2
        if "diario" in searchable:
            score += 1
        if fmt == "csv":
            score += 2
        if "download" in searchable:
            score += 1
        if score > 0:
            scored.append((score, resource))

    if scored:
        return sorted(scored, key=lambda item: item[0], reverse=True)[0][1]

    return None


def _pick_barcelona_monthly_resource(resources: list[dict], target_year: int, target_month: int) -> dict | None:
    year_token = str(target_year)
    month_token = f"{target_month:02d}"

    scored: list[tuple[int, dict]] = []
    for resource in resources:
        searchable = " ".join(
            [
                _normalize_label(str(resource.get("name", ""))),
                _normalize_label(str(resource.get("description", ""))),
                _normalize_label(str(resource.get("title", ""))),
                _normalize_label(str(resource.get("url", ""))),
            ]
        )
        fmt = str(resource.get("format", "")).lower()
        if fmt not in {"csv", "zip", "txt"}:
            continue
        if "qualitat" not in searchable and "calidad" not in searchable:
            continue
        if "aire" not in searchable:
            continue

        score = 0
        if year_token in searchable:
            score += 5
        if month_token in searchable:
            score += 4
        if fmt == "csv":
            score += 2
        if "download" in searchable:
            score += 1
        if score > 0:
            scored.append((score, resource))

    if scored:
        return sorted(scored, key=lambda item: item[0], reverse=True)[0][1]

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
        metadata_response = _get(MADRID_AIR_PACKAGE_SHOW_URL, params={"id": MADRID_AIR_DATASET_ID})
    except requests.exceptions.SSLError as exc:
        if not settings.miteco_allow_insecure_tls:
            raise requests.exceptions.SSLError(
                "TLS verification failed for the Madrid open-data catalog. Configure DTC_MITECO_CA_BUNDLE or, as a last resort, set DTC_MITECO_ALLOW_INSECURE_TLS=true."
            ) from exc
        warnings.filterwarnings("ignore", category=InsecureRequestWarning)
        metadata_response = requests.get(
            MADRID_AIR_PACKAGE_SHOW_URL,
            params={"id": MADRID_AIR_DATASET_ID},
            timeout=timeout,
            headers=REQUEST_HEADERS,
            verify=False,
        )
    metadata_response.raise_for_status()
    metadata = metadata_response.json()
    resources = metadata["result"]["resources"]
    resource = _pick_madrid_daily_resource(resources, target_year)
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


def fetch_barcelona_air_csv(target_year: int, target_month: int, timeout: int = 60) -> str | None:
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
        return requests.get(url, **request_kwargs)

    try:
        metadata_response = _get(BARCELONA_AIR_PACKAGE_SHOW_URL, params={"id": BARCELONA_AIR_DATASET_ID})
    except requests.exceptions.SSLError as exc:
        if not settings.miteco_allow_insecure_tls:
            raise requests.exceptions.SSLError(
                "TLS verification failed for the Barcelona open-data catalog. Configure DTC_MITECO_CA_BUNDLE or, as a last resort, set DTC_MITECO_ALLOW_INSECURE_TLS=true."
            ) from exc
        warnings.filterwarnings("ignore", category=InsecureRequestWarning)
        metadata_response = requests.get(
            BARCELONA_AIR_PACKAGE_SHOW_URL,
            params={"id": BARCELONA_AIR_DATASET_ID},
            timeout=timeout,
            headers=REQUEST_HEADERS,
            verify=False,
        )

    metadata_response.raise_for_status()
    metadata = metadata_response.json()
    resources = metadata["result"]["resources"]
    resource = _pick_barcelona_monthly_resource(resources, target_year, target_month)
    if resource is None:
        return None

    try:
        response = _get(resource["url"])
    except requests.exceptions.SSLError as exc:
        if not settings.miteco_allow_insecure_tls:
            raise requests.exceptions.SSLError(
                f"TLS verification failed for the Barcelona daily file for {target_year}-{target_month:02d}. Configure DTC_MITECO_CA_BUNDLE or, as a last resort, set DTC_MITECO_ALLOW_INSECURE_TLS=true."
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


def fetch_andalucia_air_csv(logical_date: date, province_code: str, timeout: int = 60) -> str | None:
    import requests

    target_year = logical_date.year
    ymd = logical_date.strftime("%Y%m%d")
    url = f"{ANDALUCIA_AIR_DAILY_BASE_URL}/{target_year}/{province_code.upper()}_{ymd}.csv"

    response = requests.get(url, timeout=timeout, headers=REQUEST_HEADERS)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.content.decode("latin-1")


def fetch_euskadi_air_zip(target_year: int, timeout: int = 60) -> bytes | None:
    import requests

    url = f"{EUSKADI_AIR_DATASET_BASE_URL.format(year=target_year)}/datos_historicos_csv.zip"
    response = requests.get(url, timeout=timeout, headers=REQUEST_HEADERS)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.content


def fetch_euskadi_stations_csv(target_year: int, timeout: int = 60) -> str | None:
    import requests

    url = f"{EUSKADI_AIR_DATASET_BASE_URL.format(year=target_year)}/estaciones.csv"
    response = requests.get(url, timeout=timeout, headers=REQUEST_HEADERS)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.content.decode("latin-1")


def fetch_murcia_air_daily(logical_date: date, station_name: str, timeout: int = 60) -> str | None:
    import requests

    params = {
        "tipo": "tablaDatosDiarios",
        "contaminantesDatosDiarios": "todos",
        "fechaDatosDiarios": logical_date.strftime("%d/%m/%Y"),
        "estacionDatosDiarios": station_name,
        "tipodatos": "grid",
    }
    response = requests.get(MURCIA_AIR_DAILY_URL, params=params, timeout=timeout, headers=REQUEST_HEADERS)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.content.decode("utf-8", errors="ignore")


def fetch_asturias_gijon_air_csv(timeout: int = 60) -> str:
    import requests

    response = requests.get(ASTURIAS_GIJON_CURRENT_CSV_URL, timeout=timeout, headers=REQUEST_HEADERS)
    response.raise_for_status()
    return response.content.decode("utf-8", errors="ignore")


def fetch_valencia_air_station_csv(station_code: str, timeout: int = 60) -> str | None:
    import requests

    station_meta = VALENCIA_STATION_CSVS.get(station_code.upper())
    if station_meta is None:
        return None

    response = requests.get(station_meta["url"], timeout=timeout, headers=REQUEST_HEADERS)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.content.decode("latin-1", errors="ignore")


def _clean_header(name: str) -> str:
    cleaned = name.strip().strip("'").strip('"')
    return _normalize_label(cleaned).replace(" ", "_")


def _slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    no_accents = "".join(char for char in normalized if not unicodedata.combining(char))
    lowered = no_accents.lower()
    safe = re.sub(r"[^a-z0-9]+", "_", lowered).strip("_")
    return safe or "unknown"


def _station_lookup_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", _slug(value))


def _classify_pollutant_header(header: str) -> str | None:
    normalized = _normalize_label(header).replace(" ", "")
    if "8h" in normalized:
        return None
    if normalized.startswith("pm10"):
        return "PM10"
    if normalized.startswith("pm2,5") or normalized.startswith("pm2.5") or normalized.startswith("pm25"):
        return "PM25"
    if normalized.startswith("no2"):
        return "NO2"
    if normalized.startswith("o3"):
        return "O3"
    if normalized.startswith("so2"):
        return "SO2"
    if normalized.startswith("co"):
        return "CO"
    return None


def parse_euskadi_stations_csv(raw_csv: str) -> dict[str, dict[str, str]]:
    reader = csv.DictReader(io.StringIO(raw_csv), delimiter=";")
    stations: dict[str, dict[str, str]] = {}
    for row in reader:
        name = (row.get("Name") or "").strip()
        if not name:
            continue
        stations[_station_lookup_key(name)] = {
            "station_name": name,
            "province": (row.get("Province") or "").strip(),
            "city": (row.get("Town") or "").strip(),
        }
    return stations


def build_euskadi_daily_index(raw_zip: bytes, stations_lookup: dict[str, dict[str, str]]) -> dict[str, list[dict]]:
    grouped: dict[tuple[str, str, str], dict[str, object]] = {}
    by_date: dict[str, list[dict]] = {}

    with zipfile.ZipFile(io.BytesIO(raw_zip)) as archive:
        for name in archive.namelist():
            if not name.startswith("datos_horarios/") or not name.lower().endswith(".csv"):
                continue
            station_file = name.split("/")[-1].rsplit(".", 1)[0]
            station_meta = stations_lookup.get(_station_lookup_key(station_file), {})
            station_name = station_meta.get("station_name") or station_file.replace("_", " ")
            city = station_meta.get("city") or "Unknown"
            province = station_meta.get("province") or "Unknown"

            province_slug = _slug(str(province))
            city_slug = _slug(str(city))
            station_slug = _slug(station_name)
            station_id = f"EK_{province_slug}_{city_slug}_{station_slug}"

            raw_text = archive.read(name).decode("latin-1")
            reader = csv.DictReader(io.StringIO(raw_text), delimiter=";")
            if reader.fieldnames is None:
                continue

            pollutant_columns: list[tuple[str, str]] = []
            for field in reader.fieldnames:
                pollutant = _classify_pollutant_header(field)
                if pollutant:
                    pollutant_columns.append((field, pollutant))
            if not pollutant_columns:
                continue

            for row in reader:
                day = (row.get("Date") or "").strip()
                if not day:
                    continue
                try:
                    d, m, y = day.split("/")
                    data_date = f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
                except ValueError:
                    continue

                for column, pollutant in pollutant_columns:
                    value = _to_float((row.get(column) or "").strip())
                    if value is None:
                        continue

                    key = (data_date, station_id, pollutant)
                    current = grouped.get(key)
                    if current is None:
                        grouped[key] = {
                            "station_name": station_name,
                            "city": city,
                            "province": province,
                            "sampling_point": station_name,
                            "station_code": station_slug.upper()[:12],
                            "province_code": "EK",
                            "municipality_code": city_slug.upper()[:12],
                            "sum": value,
                            "max": value,
                            "count": 1,
                        }
                    else:
                        current["sum"] = float(current["sum"]) + value
                        current["max"] = max(float(current["max"]), value)
                        current["count"] = int(current["count"]) + 1

    for (data_date, station_id, pollutant), agg in grouped.items():
        count = int(agg["count"])
        record = {
            "source": "air_quality",
            "data_date": data_date,
            "station_id": station_id,
            "station_name": agg["station_name"],
            "pollutant": pollutant,
            "daily_avg_value": float(agg["sum"]) / count,
            "daily_max_value": float(agg["max"]),
            "valid_measurements": count,
            "station_code": agg["station_code"],
            "province_code": agg["province_code"],
            "municipality_code": agg["municipality_code"],
            "sampling_point": agg["sampling_point"],
            "city": agg["city"],
            "province": agg["province"],
            "source_system": "air_quality",
        }
        by_date.setdefault(data_date, []).append(record)

    for day, records in by_date.items():
        by_date[day] = sorted(records, key=lambda item: (item["city"], item["station_id"], item["pollutant"]))
    return by_date


def parse_andalucia_air_csv(raw_csv: str, logical_date: date, execution_ts: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(raw_csv), delimiter=";")
    grouped: dict[tuple[str, str, str, str], list[float]] = {}

    for row in reader:
        normalized_row = {_clean_header(key): (value or "").strip() for key, value in row.items() if key is not None}
        fecha = normalized_row.get("f_fecha", "")
        if not fecha:
            continue
        if not fecha.startswith(logical_date.strftime("%Y/%m/%d")):
            continue

        province_name = normalized_row.get("d_provincia", "").strip()
        municipality_name = normalized_row.get("d_municipio", "").strip()
        station_name = normalized_row.get("d_estacion", "").strip()
        if not province_name or not municipality_name or not station_name:
            continue

        for pollutant in ("pm10", "pm25", "no2", "o3", "so2"):
            raw_value = normalized_row.get(pollutant, "")
            value = _to_float(raw_value)
            if value is None:
                continue
            grouped.setdefault((province_name, municipality_name, station_name, pollutant.upper()), []).append(value)

    records: list[dict] = []
    for (province_name, municipality_name, station_name, pollutant), values in grouped.items():
        province_slug = _slug(province_name)
        municipality_slug = _slug(municipality_name)
        station_slug = _slug(station_name)
        station_id = f"AN_{province_slug}_{municipality_slug}_{station_slug}"
        records.append(
            {
                "source": "air_quality",
                "data_date": logical_date.isoformat(),
                "execution_date": execution_ts,
                "ingestion_ts": execution_ts,
                "station_id": station_id,
                "station_name": station_name,
                "pollutant": pollutant,
                "daily_avg_value": sum(values) / len(values),
                "daily_max_value": max(values),
                "valid_measurements": len(values),
                "station_code": station_slug.upper(),
                "province_code": "AN",
                "municipality_code": municipality_slug.upper()[:12],
                "sampling_point": station_name,
                "city": municipality_name.title(),
                "province": province_name.title(),
                "source_system": "air_quality",
            }
        )

    return sorted(records, key=lambda item: (item["city"], item["station_id"], item["pollutant"]))


def parse_murcia_air_payload(raw_payload: str, logical_date: date, execution_ts: str, station_name: str) -> list[dict]:
    grouped: dict[str, list[float]] = {}
    station_slug = _slug(station_name)
    station_id = f"MC_murcia_murcia_{station_slug}"
    pollutant_map = {
        "NO2": "NO2",
        "O3": "O3",
        "PM10": "PM10",
        "PM25": "PM25",
        "SO2": "SO2",
    }

    for object_match in re.finditer(r"\{([^{}]+)\}", raw_payload):
        chunk = object_match.group(1)
        values = {key: value for key, value in re.findall(r"([A-Za-z0-9]+):'([^']*)'", chunk)}

        fecha_raw = values.get("fecha", "")
        if not fecha_raw.startswith(logical_date.strftime("%d/%m/%Y")):
            continue

        for source_key, pollutant in pollutant_map.items():
            raw_value = values.get(source_key, "")
            if raw_value in {"---", ""}:
                continue
            numeric = _to_float(raw_value)
            if numeric is None:
                continue
            grouped.setdefault(pollutant, []).append(numeric)

    records: list[dict] = []
    for pollutant, measurements in grouped.items():
        records.append(
            {
                "source": "air_quality",
                "data_date": logical_date.isoformat(),
                "execution_date": execution_ts,
                "ingestion_ts": execution_ts,
                "station_id": station_id,
                "station_name": station_name,
                "pollutant": pollutant,
                "daily_avg_value": sum(measurements) / len(measurements),
                "daily_max_value": max(measurements),
                "valid_measurements": len(measurements),
                "station_code": station_slug.upper()[:12],
                "province_code": "30",
                "municipality_code": "030",
                "sampling_point": station_name,
                "city": "Murcia",
                "province": "Murcia",
                "source_system": "air_quality",
            }
        )

    return sorted(records, key=lambda item: (item["station_id"], item["pollutant"]))


def parse_asturias_gijon_air_csv(raw_csv: str, logical_date: date, execution_ts: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(raw_csv))
    grouped: dict[tuple[str, str, str], list[float]] = {}
    pollutant_columns = {
        "NO2": "NO2",
        "O3": "O3",
        "PM10": "PM10",
        "PM25": "PM25",
        "SO2": "SO2",
    }

    for row in reader:
        if (row.get("Fecha") or "").strip() != logical_date.isoformat():
            continue
        station_title = (row.get("Título") or "").strip()
        station_code = (row.get("Estación") or "").strip() or _slug(station_title)
        if not station_title:
            continue

        for column, pollutant in pollutant_columns.items():
            value = _to_float(row.get(column))
            if value is None:
                continue
            grouped.setdefault((station_code, station_title, pollutant), []).append(value)

    records: list[dict] = []
    for (station_code, station_title, pollutant), measurements in grouped.items():
        station_slug = _slug(station_title)
        records.append(
            {
                "source": "air_quality",
                "data_date": logical_date.isoformat(),
                "execution_date": execution_ts,
                "ingestion_ts": execution_ts,
                "station_id": f"AS_gijon_{station_code}",
                "station_name": station_title,
                "pollutant": pollutant,
                "daily_avg_value": sum(measurements) / len(measurements),
                "daily_max_value": max(measurements),
                "valid_measurements": len(measurements),
                "station_code": station_slug.upper()[:12],
                "province_code": "33",
                "municipality_code": "024",
                "sampling_point": station_title,
                "city": "Gijon",
                "province": "Asturias",
                "source_system": "air_quality",
            }
        )

    return sorted(records, key=lambda item: (item["station_id"], item["pollutant"]))


def parse_valencia_station_air_csv(
    raw_csv: str,
    logical_date: date,
    execution_ts: str,
    station_code: str,
    station_name: str,
) -> list[dict]:
    reader = csv.DictReader(io.StringIO(raw_csv), delimiter=";")
    pollutant_candidates = {
        "PM10": ("pm10",),
        "PM25": ("pm2.5", "pm2,5", "pm25"),
        "NO2": ("no2",),
        "O3": ("ozono", "o3"),
        "SO2": ("so2",),
    }

    date_str = logical_date.strftime("%d/%m/%Y")
    pollutant_values: dict[str, float] = {}

    for row in reader:
        normalized = {_normalize_label(str(key)): (value or "").strip() for key, value in row.items() if key}
        row_date = normalized.get("fecha", "")
        if row_date != date_str:
            continue
        for pollutant, tokens in pollutant_candidates.items():
            for key, value in normalized.items():
                if not value:
                    continue
                if not any(token in key for token in tokens):
                    continue
                numeric = _to_float(value)
                if numeric is not None:
                    pollutant_values[pollutant] = numeric
                    break

    records: list[dict] = []
    for pollutant, value in pollutant_values.items():
        records.append(
            {
                "source": "air_quality",
                "data_date": logical_date.isoformat(),
                "execution_date": execution_ts,
                "ingestion_ts": execution_ts,
                "station_id": f"46_250_{station_code.upper()}",
                "station_name": station_name,
                "pollutant": pollutant,
                "daily_avg_value": value,
                "daily_max_value": value,
                "valid_measurements": 1,
                "station_code": station_code.upper(),
                "province_code": "46",
                "municipality_code": "250",
                "sampling_point": station_name,
                "city": "Valencia",
                "province": "Valencia",
                "source_system": "air_quality",
            }
        )

    return sorted(records, key=lambda item: (item["station_id"], item["pollutant"]))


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


def _pick(row: dict[str, str], *candidates: str) -> str:
    for candidate in candidates:
        if candidate in row and row[candidate] is not None:
            value = str(row[candidate]).strip()
            if value:
                return value
    return ""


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
    day_column_upper = day_column.upper()
    valid_column_upper = f"V{logical_date.day:02d}"
    records: list[dict] = []

    for row in reader:
        if _pick(row, "anno", "ANO") != str(logical_date.year):
            continue
        if _pick(row, "mes", "MES") != str(logical_date.month):
            continue

        province_code = _pick(row, "provincia", "PROVINCIA").zfill(2)
        municipality_code = _pick(row, "municipio", "MUNICIPIO").zfill(3)
        city_meta = TOP_CITY_CONFIG.get((province_code, municipality_code))
        if city_meta is None:
            continue

        quality_flag = _pick(row, valid_column_upper, valid_column_upper.lower())
        if quality_flag and quality_flag.upper() != "V":
            continue

        measurement = _to_float(_pick(row, day_column, day_column_upper))
        if measurement is None:
            continue

        station_code = _pick(row, "estacion", "ESTACION").zfill(3)
        station_id = f"{province_code}_{municipality_code}_{station_code}"
        sampling_point = _pick(row, "punto muestreo", "punto_muestreo", "PUNTO_MUESTREO")

        records.append(
            {
                "source": "air_quality",
                "data_date": logical_date.isoformat(),
                "execution_date": execution_ts,
                "ingestion_ts": execution_ts,
                "station_id": station_id,
                "station_name": sampling_point or station_id,
                "pollutant": _pick(row, "magnitud", "MAGNITUD").zfill(2),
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


def _normalize_station_code(value: str) -> str:
    compact = "".join(ch for ch in value if ch.isalnum())
    if compact.isdigit():
        return compact.zfill(3)
    return compact.upper()[:12] if compact else "UNK"


def _normalize_pollutant_code(value: str) -> str:
    compact = value.strip()
    if compact.isdigit():
        return compact.zfill(2)
    return compact.upper()


def parse_barcelona_air_csv(raw_csv: str, logical_date: date, execution_ts: str) -> list[dict]:
    reader = _csv_reader(raw_csv)
    grouped: dict[tuple[str, str], list[float]] = {}

    for row in reader:
        year_value = _pick(row, "any", "ANY", "ano", "ANO")
        month_value = _pick(row, "mes", "MES")
        day_value = _pick(row, "dia", "DIA")
        if year_value != str(logical_date.year):
            continue
        if month_value != str(logical_date.month):
            continue
        if day_value != str(logical_date.day):
            continue

        station_name = _pick(row, "estacio", "ESTACIO", "estacion", "ESTACION")
        pollutant = _pick(row, "codi_contaminant", "CODI_CONTAMINANT", "contaminant", "CONTAMINANT")
        if not station_name or not pollutant:
            continue

        value = _to_float(_pick(row, "valor", "VALOR", "value", "VALUE", "concentracio", "CONCENTRACIO"))
        if value is None:
            continue

        grouped.setdefault((station_name, pollutant), []).append(value)

    records: list[dict] = []
    for (station_name, pollutant), values in grouped.items():
        station_code = _normalize_station_code(station_name)
        pollutant_code = _normalize_pollutant_code(pollutant)
        station_id = f"08_019_{station_code}"
        records.append(
            {
                "source": "air_quality",
                "data_date": logical_date.isoformat(),
                "execution_date": execution_ts,
                "ingestion_ts": execution_ts,
                "station_id": station_id,
                "station_name": station_name,
                "pollutant": pollutant_code,
                "daily_avg_value": sum(values) / len(values),
                "daily_max_value": max(values),
                "valid_measurements": len(values),
                "station_code": station_code,
                "province_code": "08",
                "municipality_code": "019",
                "sampling_point": station_name,
                "city": "Barcelona",
                "province": "Barcelona",
                "source_system": "air_quality",
            }
        )

    return sorted(records, key=lambda item: (item["station_id"], item["pollutant"]))


class AirQualityExtractor:
    source_name = "air_quality"
    grain = "daily"

    def __init__(self) -> None:
        self._madrid_year_cache: dict[int, str | None] = {}
        self._barcelona_month_cache: dict[tuple[int, int], str | None] = {}
        self._andalucia_day_cache: dict[tuple[date, str], str | None] = {}
        self._euskadi_year_zip_cache: dict[int, bytes | None] = {}
        self._euskadi_year_stations_cache: dict[int, dict[str, dict[str, str]]] = {}
        self._euskadi_daily_index_cache: dict[int, dict[str, list[dict]]] = {}
        self._murcia_day_station_cache: dict[tuple[date, str], str | None] = {}
        self._asturias_csv_cache: str | None = None
        self._valencia_station_cache: dict[str, str | None] = {}

    def _cached_madrid_text(self, target_year: int) -> str | None:
        if target_year not in self._madrid_year_cache:
            self._madrid_year_cache[target_year] = fetch_miteco_air_csv(target_year)
        return self._madrid_year_cache[target_year]

    def _cached_barcelona_text(self, target_year: int, target_month: int) -> str | None:
        key = (target_year, target_month)
        if key not in self._barcelona_month_cache:
            self._barcelona_month_cache[key] = fetch_barcelona_air_csv(target_year, target_month)
        return self._barcelona_month_cache[key]

    def _cached_andalucia_text(self, logical_date: date, province_code: str) -> str | None:
        key = (logical_date, province_code)
        if key not in self._andalucia_day_cache:
            self._andalucia_day_cache[key] = fetch_andalucia_air_csv(logical_date, province_code)
        return self._andalucia_day_cache[key]

    def _cached_euskadi_zip(self, target_year: int) -> bytes | None:
        if target_year not in self._euskadi_year_zip_cache:
            self._euskadi_year_zip_cache[target_year] = fetch_euskadi_air_zip(target_year)
        return self._euskadi_year_zip_cache[target_year]

    def _cached_euskadi_stations(self, target_year: int) -> dict[str, dict[str, str]]:
        if target_year not in self._euskadi_year_stations_cache:
            raw_stations = fetch_euskadi_stations_csv(target_year)
            self._euskadi_year_stations_cache[target_year] = parse_euskadi_stations_csv(raw_stations) if raw_stations else {}
        return self._euskadi_year_stations_cache[target_year]

    def _cached_euskadi_daily_index(self, target_year: int) -> dict[str, list[dict]]:
        if target_year not in self._euskadi_daily_index_cache:
            raw_zip = self._cached_euskadi_zip(target_year)
            stations = self._cached_euskadi_stations(target_year)
            self._euskadi_daily_index_cache[target_year] = (
                build_euskadi_daily_index(raw_zip, stations) if raw_zip is not None else {}
            )
        return self._euskadi_daily_index_cache[target_year]

    def _cached_murcia_day_station(self, logical_date: date, station_name: str) -> str | None:
        key = (logical_date, station_name)
        if key not in self._murcia_day_station_cache:
            self._murcia_day_station_cache[key] = fetch_murcia_air_daily(logical_date, station_name)
        return self._murcia_day_station_cache[key]

    def _cached_asturias_csv(self) -> str | None:
        if self._asturias_csv_cache is None:
            try:
                self._asturias_csv_cache = fetch_asturias_gijon_air_csv()
            except Exception:
                self._asturias_csv_cache = ""
        return self._asturias_csv_cache or None

    def _cached_valencia_station_csv(self, station_code: str) -> str | None:
        code = station_code.upper()
        if code not in self._valencia_station_cache:
            self._valencia_station_cache[code] = fetch_valencia_air_station_csv(code)
        return self._valencia_station_cache[code]

    def extract(self, request: ExtractionRequest) -> ExtractResult:
        target_year = request.logical_date.year
        target_month = request.logical_date.month
        madrid_csv = self._cached_madrid_text(target_year)
        barcelona_csv = self._cached_barcelona_text(target_year, target_month)
        andalucia_csvs = [
            self._cached_andalucia_text(request.logical_date, province_code)
            for province_code in ANDALUCIA_PROVINCE_CODES
        ]
        has_andalucia = any(payload is not None for payload in andalucia_csvs)
        euskadi_daily_index = self._cached_euskadi_daily_index(target_year)
        euskadi_records = euskadi_daily_index.get(request.logical_date.isoformat(), [])
        asturias_csv = self._cached_asturias_csv()
        valencia_payloads = [
            (code, self._cached_valencia_station_csv(code))
            for code in VALENCIA_STATION_CSVS
        ]
        murcia_payloads = [
            (station_name, self._cached_murcia_day_station(request.logical_date, station_name))
            for station_name in MURCIA_STATIONS
        ]

        if (
            madrid_csv is None
            and barcelona_csv is None
            and not has_andalucia
            and not euskadi_records
            and asturias_csv is None
            and all(payload is None for _, payload in valencia_payloads)
            and all(payload is None for _, payload in murcia_payloads)
        ):
            raise RuntimeError(
                f"No daily air-quality resources found for {target_year}-{target_month:02d} in datasets "
                f"{MADRID_AIR_DATASET_ID} (Madrid), {BARCELONA_AIR_DATASET_ID} (Barcelona), "
                "Andalucía SIVA daily files, Euskadi Open Data historical files, Valencia Open Data station series, "
                "Murcia SINQLAIR, and Asturias Open Data."
            )

        records: list[dict] = []
        if madrid_csv:
            records.extend(parse_miteco_air_csv(madrid_csv, request.logical_date, request.execution_ts.isoformat()))
        if barcelona_csv:
            records.extend(parse_barcelona_air_csv(barcelona_csv, request.logical_date, request.execution_ts.isoformat()))
        for andalucia_csv in andalucia_csvs:
            if andalucia_csv:
                records.extend(parse_andalucia_air_csv(andalucia_csv, request.logical_date, request.execution_ts.isoformat()))
        if asturias_csv:
            records.extend(parse_asturias_gijon_air_csv(asturias_csv, request.logical_date, request.execution_ts.isoformat()))
        for station_code, valencia_payload in valencia_payloads:
            if not valencia_payload:
                continue
            station_name = VALENCIA_STATION_CSVS[station_code]["station_name"]
            records.extend(
                parse_valencia_station_air_csv(
                    valencia_payload,
                    request.logical_date,
                    request.execution_ts.isoformat(),
                    station_code=station_code,
                    station_name=station_name,
                )
            )
        for station_name, murcia_payload in murcia_payloads:
            if murcia_payload:
                records.extend(
                    parse_murcia_air_payload(
                        murcia_payload,
                        request.logical_date,
                        request.execution_ts.isoformat(),
                        station_name=station_name,
                    )
                )
        for base_record in euskadi_records:
            records.append(
                {
                    **base_record,
                    "execution_date": request.execution_ts.isoformat(),
                    "ingestion_ts": request.execution_ts.isoformat(),
                }
            )

        metadata = build_partition_metadata(self.source_name, request.logical_date, self.grain)
        return ExtractResult(metadata=metadata, records=records)
