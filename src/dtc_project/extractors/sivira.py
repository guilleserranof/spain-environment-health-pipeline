from __future__ import annotations

import csv
import io
from zipfile import ZipFile
import xml.etree.ElementTree as ET
from datetime import date
import unicodedata

from dtc_project.models import ExtractResult, ExtractionRequest
from dtc_project.utils import build_partition_metadata, iso_week_start


SIVIRA_WORKBOOK_URL_TEMPLATE = "https://docsivira.isciii.es/excel/tablas_informe_SiVIRA_{year}{week:02d}.xlsx"
SIVIRA_FIRST_AVAILABLE_YEAR = 2024
SIVIRA_FIRST_AVAILABLE_WEEK = 21
SIVIRA_TARGET_SHEETS = ("Tasa_IRA_AP_tempo", "tasa_iras_tempo_nac")
_NS = {
    "x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}
def fetch_sivira_workbook(logical_date: date, timeout: int = 60) -> bytes:
    import requests

    week_start = iso_week_start(logical_date)
    iso_year, iso_week, _ = week_start.isocalendar()
    url = SIVIRA_WORKBOOK_URL_TEMPLATE.format(year=iso_year, week=iso_week)
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    return response.content


def _pick(row: dict[str, str], *candidates: str) -> str:
    for candidate in candidates:
        if candidate in row and row[candidate] != "":
            return row[candidate]
    return ""


def _to_rate(value: str) -> float | None:
    cleaned = value.strip().replace(",", ".")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _xlsx_shared_strings(zf: ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    values: list[str] = []
    for si in root.findall("x:si", _NS):
        texts = [node.text or "" for node in si.findall(".//x:t", _NS)]
        values.append("".join(texts))
    return values


def _normalize_sheet_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return normalized.lower().replace(" ", "").replace("-", "").replace("º", "").replace("n°", "")


def _xlsx_sheet_map(zf: ZipFile) -> dict[str, str]:
    workbook = ET.fromstring(zf.read("xl/workbook.xml"))
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    rel_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels}
    sheets = workbook.find("x:sheets", _NS)
    if sheets is None:
        raise ValueError("SiVIRA workbook does not contain any sheets")
    sheet_map: dict[str, str] = {}
    for sheet in sheets:
        rel_id = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
        sheet_map[sheet.attrib.get("name", "")] = "xl/" + rel_map[rel_id]
    return sheet_map


def _sheet_rows_from_path(zf: ZipFile, sheet_path: str, shared_strings: list[str]) -> list[list[str]]:
    root = ET.fromstring(zf.read(sheet_path))
    rows: list[list[str]] = []
    for row in root.findall(".//x:sheetData/x:row", _NS):
        values: list[str] = []
        for cell in row.findall("x:c", _NS):
            cell_type = cell.attrib.get("t")
            raw_value = cell.findtext("x:v", default="", namespaces=_NS)
            if cell_type == "s" and raw_value:
                values.append(shared_strings[int(raw_value)])
            else:
                values.append(raw_value)
        rows.append(values)
    return rows


def inspect_sivira_workbook(raw_xlsx: bytes, preview_rows: int = 3) -> list[dict]:
    with ZipFile(io.BytesIO(raw_xlsx)) as zf:
        shared_strings = _xlsx_shared_strings(zf)
        sheet_map = _xlsx_sheet_map(zf)
        inspection: list[dict] = []
        for sheet_name, sheet_path in sheet_map.items():
            rows = _sheet_rows_from_path(zf, sheet_path, shared_strings)
            inspection.append(
                {
                    "sheet_name": sheet_name,
                    "normalized_name": _normalize_sheet_name(sheet_name),
                    "header": rows[0] if rows else [],
                    "preview_rows": rows[1 : 1 + preview_rows] if len(rows) > 1 else [],
                }
            )
        return inspection


def _xlsx_sheet_path(zf: ZipFile, sheet_names: tuple[str, ...], shared_strings: list[str]) -> str:
    sheet_map = _xlsx_sheet_map(zf)
    for sheet_name in sheet_names:
        if sheet_name in sheet_map:
            return sheet_map[sheet_name]

    normalized_targets = {_normalize_sheet_name(name) for name in sheet_names}
    for name, path in sheet_map.items():
        normalized_name = _normalize_sheet_name(name)
        if normalized_name in normalized_targets:
            return path
        if all(token in normalized_name for token in ("tasa", "ira", "tempo")) and any(
            token in normalized_name for token in ("nac", "ap")
        ):
            return path

    expected_headers = {"ano_semana"}
    expected_rate_headers = {"tasa_ira_pond", "tasa_iras_pond"}
    for _, path in sheet_map.items():
        rows = _sheet_rows_from_path(zf, path, shared_strings)
        if not rows:
            continue
        header = {value.strip() for value in rows[0] if value.strip()}
        if expected_headers.issubset(header) and expected_rate_headers.intersection(header):
            return path

    raise ValueError(f"SiVIRA workbook sheets {sheet_names!r} not found")


def _xlsx_rows(raw_xlsx: bytes, sheet_names: tuple[str, ...]) -> list[list[str]]:
    with ZipFile(io.BytesIO(raw_xlsx)) as zf:
        shared_strings = _xlsx_shared_strings(zf)
        sheet_path = _xlsx_sheet_path(zf, sheet_names, shared_strings)
        return _sheet_rows_from_path(zf, sheet_path, shared_strings)


def _sivira_week_code(logical_date: date) -> int:
    week_start = iso_week_start(logical_date)
    iso_year, iso_week, _ = week_start.isocalendar()
    return iso_year * 100 + iso_week


def sivira_week_available(logical_date: date) -> bool:
    return _sivira_week_code(logical_date) >= (SIVIRA_FIRST_AVAILABLE_YEAR * 100 + SIVIRA_FIRST_AVAILABLE_WEEK)


def parse_sivira_workbook(raw_xlsx: bytes, logical_date: date, execution_ts: str) -> list[dict]:
    target_week_start = iso_week_start(logical_date)
    target_week_code = _sivira_week_code(target_week_start)
    rows = _xlsx_rows(raw_xlsx, SIVIRA_TARGET_SHEETS)
    if not rows:
        return []
    header = rows[0]
    normalized_header = {_normalize_sheet_name(value): value for value in header}
    source_sheet = "unknown"
    rate_metric_name = "unknown"
    if "tasa_ira_pond" in normalized_header:
        source_sheet = "Tasa_IRA_AP_tempo"
        rate_metric_name = "tasa_ira_pond"
    elif "tasa_iras_pond" in normalized_header:
        source_sheet = "tasa_iras_tempo_nac"
        rate_metric_name = "tasa_iras_pond"
    records: list[dict] = []
    for values in rows[1:]:
        row = dict(zip(header, values))
        week_code = row.get("ano_semana", "").strip()
        if not week_code:
            continue
        if int(week_code) != target_week_code:
            continue
        records.append(
            {
                "source": "sivira",
                "data_date": target_week_start.isoformat(),
                "execution_date": execution_ts,
                "ingestion_ts": execution_ts,
                "epi_year": target_week_start.isocalendar().year,
                "epi_week": target_week_start.isocalendar().week,
                "week_start": target_week_start.isoformat(),
                "geography": "national",
                "ira_cases": None,
                "ira_rate": _to_rate(row.get("tasa_ira_pond", "") or row.get("tasa_iras_pond", "")),
                "season": row.get("Temporada", "") or row.get("tempo", ""),
                "source_sheet": source_sheet,
                "rate_metric_name": rate_metric_name,
            }
        )
    return records


def parse_sivira_csv(raw_csv: str, logical_date: date, execution_ts: str) -> list[dict]:
    target_week_start = iso_week_start(logical_date)
    reader = csv.DictReader(io.StringIO(raw_csv))
    records: list[dict] = []
    for row in reader:
        year = _pick(row, "epi_year", "year", "anio")
        week = _pick(row, "epi_week", "week", "semana")
        if not year or not week:
            continue
        week_start = date.fromisocalendar(int(year), int(week), 1)
        if week_start != target_week_start:
            continue
        records.append(
            {
                "source": "sivira",
                "data_date": target_week_start.isoformat(),
                "execution_date": execution_ts,
                "ingestion_ts": execution_ts,
                "epi_year": week_start.isocalendar().year,
                "epi_week": week_start.isocalendar().week,
                "week_start": week_start.isoformat(),
                "geography": _pick(row, "geography", "ambito", "territorio", "ccaa", "region") or "national",
                "ira_cases": _to_rate(_pick(row, "ira_cases", "casos_ira", "cases")) or 0.0,
                "ira_rate": _to_rate(_pick(row, "ira_rate", "tasa_ira", "rate")),
                "season": _pick(row, "season", "temporada", "tempo"),
                "source_sheet": _pick(row, "source_sheet") or "unknown",
                "rate_metric_name": _pick(row, "rate_metric_name") or "unknown",
            }
        )
    return sorted(records, key=lambda item: item["geography"])


class SiviraExtractor:
    source_name = "sivira"
    grain = "weekly"

    def __init__(self) -> None:
        self._week_cache: dict[int, bytes] = {}

    def extract(self, request: ExtractionRequest) -> ExtractResult:
        logical_week = iso_week_start(request.logical_date)
        records: list[dict]
        if not sivira_week_available(logical_week):
            records = []
        else:
            cache_key = _sivira_week_code(logical_week)
            workbook = self._week_cache.get(cache_key)
            if workbook is None:
                workbook = fetch_sivira_workbook(logical_week)
                self._week_cache[cache_key] = workbook
            records = parse_sivira_workbook(workbook, logical_week, request.execution_ts.isoformat())
        partition = build_partition_metadata(self.source_name, logical_week, self.grain)
        return ExtractResult(metadata=partition, records=records)
