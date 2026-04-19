from datetime import date, datetime
import io
import zipfile
from pathlib import Path

from dtc_project.extractors.aemet import parse_aemet_payload
from dtc_project.extractors.aemet import AemetExtractor, fetch_aemet_metadata
from dtc_project.extractors.air_quality import AirQualityExtractor, fetch_miteco_air_csv, parse_miteco_air_csv
from dtc_project.extractors.sivira import (
    SiviraExtractor,
    fetch_sivira_workbook,
    inspect_sivira_workbook,
    parse_sivira_csv,
    parse_sivira_workbook,
    sivira_week_available,
)
from dtc_project.models import ExtractionRequest


FIXTURES = Path(__file__).parent / "fixtures"


def _build_sivira_workbook(
    *,
    sheet_name: str,
    week_code: str,
    rate_column: str,
    rate_value: str,
    season_column: str,
    season_value: str,
) -> bytes:
    shared_strings = [
        sheet_name,
        "ano_semana",
        rate_column,
        season_column,
        week_code,
        rate_value,
        season_value,
    ]
    workbook_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
      xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
      <sheets>
        <sheet name="{sheet_name}" sheetId="1" r:id="rId1"/>
      </sheets>
    </workbook>"""
    rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
    </Relationships>"""
    shared_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="7" uniqueCount="7">
      <si><t>{shared_strings[0]}</t></si>
      <si><t>{shared_strings[1]}</t></si>
      <si><t>{shared_strings[2]}</t></si>
      <si><t>{shared_strings[3]}</t></si>
      <si><t>{shared_strings[4]}</t></si>
      <si><t>{shared_strings[5]}</t></si>
      <si><t>{shared_strings[6]}</t></si>
    </sst>"""
    sheet_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
      <sheetData>
        <row r="1">
          <c r="A1" t="s"><v>1</v></c>
          <c r="B1" t="s"><v>2</v></c>
          <c r="C1" t="s"><v>3</v></c>
        </row>
        <row r="2">
          <c r="A2" t="s"><v>4</v></c>
          <c r="B2" t="s"><v>5</v></c>
          <c r="C2" t="s"><v>6</v></c>
        </row>
      </sheetData>
    </worksheet>"""

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", workbook_xml)
        archive.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        archive.writestr("xl/sharedStrings.xml", shared_xml)
        archive.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buffer.getvalue()


def test_parse_aemet_payload_keeps_all_matching_rows_for_logical_date() -> None:
    import json

    payload = json.loads((FIXTURES / "aemet_payload.json").read_text(encoding="utf-8"))

    records = parse_aemet_payload(payload, date(2025, 1, 6), "2025-01-06T10:00:00")

    assert len(records) == 2
    madrid_record = next(item for item in records if item["station_id"] == "3195")
    assert madrid_record["mean_temperature_c"] == 8.5
    assert madrid_record["precipitation_mm"] == 0.0


def test_parse_miteco_air_csv_filters_top_city_rows_for_logical_date() -> None:
    raw_csv = """provincia,municipio,estacion,magnitud,punto muestreo,anno,mes,d01,d02
28,079,004,08,28079004_8_8,2023,1,12,11
08,019,001,08,08019001_8_8,2023,1,9,8
12,999,001,08,12999001_8_8,2023,1,7,6
"""

    records = parse_miteco_air_csv(raw_csv, date(2023, 1, 1), "2023-01-01T12:00:00")

    assert len(records) == 2
    assert {item["city"] for item in records} == {"Madrid", "Barcelona"}
    assert all(item["source_system"] == "air_quality" for item in records)
    assert all(item["valid_measurements"] == 1 for item in records)


def test_parse_sivira_csv_filters_target_epi_week() -> None:
    raw_csv = (FIXTURES / "sivira_sample.csv").read_text(encoding="utf-8")

    records = parse_sivira_csv(raw_csv, date(2025, 1, 8), "2025-01-08T12:00:00")

    assert len(records) == 2
    assert records[0]["week_start"] == "2025-01-06"
    assert records[0]["epi_week"] == 2


def test_parse_sivira_workbook_extracts_weekly_national_rate() -> None:
    raw_xlsx = _build_sivira_workbook(
        sheet_name="Tasa_IRA_AP_tempo",
        week_code="202421",
        rate_column="tasa_ira_pond",
        rate_value="123.45",
        season_column="Temporada",
        season_value="2023-2024",
    )

    records = parse_sivira_workbook(raw_xlsx, date(2024, 5, 21), "2024-05-21T12:00:00")

    assert len(records) == 1
    assert records[0]["week_start"] == "2024-05-20"
    assert records[0]["epi_week"] == 21
    assert records[0]["geography"] == "national"
    assert records[0]["ira_rate"] is not None
    assert records[0]["source_sheet"] == "Tasa_IRA_AP_tempo"
    assert records[0]["rate_metric_name"] == "tasa_ira_pond"


def test_parse_sivira_workbook_falls_back_to_header_matching_when_sheet_name_changes() -> None:
    shared_strings = [
        "Weekly IRA rates",
        "ano_semana",
        "tasa_ira_pond",
        "Temporada",
        "202421",
        "123.45",
        "2023-2024",
    ]
    workbook_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
      xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
      <sheets>
        <sheet name="Weekly IRA rates" sheetId="1" r:id="rId1"/>
      </sheets>
    </workbook>"""
    rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
    </Relationships>"""
    shared_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="7" uniqueCount="7">
      <si><t>Weekly IRA rates</t></si>
      <si><t>ano_semana</t></si>
      <si><t>tasa_ira_pond</t></si>
      <si><t>Temporada</t></si>
      <si><t>202421</t></si>
      <si><t>123.45</t></si>
      <si><t>2023-2024</t></si>
    </sst>"""
    sheet_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
      <sheetData>
        <row r="1">
          <c r="A1" t="s"><v>1</v></c>
          <c r="B1" t="s"><v>2</v></c>
          <c r="C1" t="s"><v>3</v></c>
        </row>
        <row r="2">
          <c r="A2" t="s"><v>4</v></c>
          <c r="B2" t="s"><v>5</v></c>
          <c r="C2" t="s"><v>6</v></c>
        </row>
      </sheetData>
    </worksheet>"""

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", workbook_xml)
        archive.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        archive.writestr("xl/sharedStrings.xml", shared_xml)
        archive.writestr("xl/worksheets/sheet1.xml", sheet_xml)

    records = parse_sivira_workbook(buffer.getvalue(), date(2024, 5, 21), "2024-05-21T12:00:00")

    assert len(records) == 1
    assert records[0]["ira_rate"] == 123.45


def test_parse_sivira_workbook_supports_2025_national_sheet_shape() -> None:
    raw_xlsx = _build_sivira_workbook(
        sheet_name="tasa_iras_tempo_nac",
        week_code="202501",
        rate_column="tasa_iras_pond",
        rate_value="77.7",
        season_column="tempo",
        season_value="2024-2025",
    )

    records = parse_sivira_workbook(raw_xlsx, date(2025, 1, 1), "2025-01-01T12:00:00")

    assert len(records) == 1
    assert records[0]["week_start"] == "2024-12-30"
    assert records[0]["epi_week"] == 1
    assert records[0]["ira_rate"] is not None
    assert records[0]["source_sheet"] == "tasa_iras_tempo_nac"
    assert records[0]["rate_metric_name"] == "tasa_iras_pond"


def test_sivira_week_available_respects_first_published_week() -> None:
    assert sivira_week_available(date(2024, 5, 21)) is True
    assert sivira_week_available(date(2024, 5, 14)) is False


def test_aemet_extractor_uses_two_step_fetch(monkeypatch) -> None:
    import json

    metadata = json.loads((FIXTURES / "aemet_metadata.json").read_text(encoding="utf-8"))
    payload = json.loads((FIXTURES / "aemet_payload.json").read_text(encoding="utf-8"))

    monkeypatch.setattr("dtc_project.extractors.aemet.fetch_aemet_metadata", lambda _: metadata)
    monkeypatch.setattr("dtc_project.extractors.aemet.fetch_aemet_payload", lambda _: payload)

    extractor = AemetExtractor()
    request = ExtractionRequest(
        source="aemet",
        logical_date=date(2025, 1, 6),
        mode="backfill",
        execution_ts=datetime(2025, 1, 6, 10, 0, 0),
    )

    result = extractor.extract(request)

    assert result.metadata.partition_key.endswith("/day=06/data.jsonl")
    assert len(result.records) == 2


def test_air_quality_and_sivira_extractors_build_expected_metadata(monkeypatch) -> None:
    raw_air = (FIXTURES / "air_quality_daily_sample.csv").read_text(encoding="utf-8")
    raw_sivira = _build_sivira_workbook(
        sheet_name="Tasa_IRA_AP_tempo",
        week_code="202421",
        rate_column="tasa_ira_pond",
        rate_value="123.45",
        season_column="Temporada",
        season_value="2023-2024",
    )
    monkeypatch.setattr("dtc_project.extractors.air_quality.fetch_miteco_air_csv", lambda _: raw_air)
    monkeypatch.setattr("dtc_project.extractors.sivira.fetch_sivira_workbook", lambda _: raw_sivira)

    execution_ts = datetime(2025, 1, 6, 9, 0, 0)
    air_result = AirQualityExtractor().extract(
        ExtractionRequest(source="air_quality", logical_date=date(2025, 1, 6), mode="backfill", execution_ts=execution_ts)
    )
    sivira_result = SiviraExtractor().extract(
        ExtractionRequest(source="sivira", logical_date=date(2024, 5, 21), mode="backfill", execution_ts=execution_ts)
    )

    assert air_result.metadata.grain == "daily"
    assert air_result.records[0]["ingestion_ts"] == "2025-01-06T09:00:00"
    assert sivira_result.metadata.partition_key.endswith("epi_week=21/data.jsonl")
    assert sivira_result.records[0]["geography"] == "national"


def test_fetch_sivira_workbook_uses_weekly_excel_url(monkeypatch) -> None:
    captured: list[str] = []

    class FakeResponse:
        content = b"example"

        def raise_for_status(self) -> None:
            return None

    def fake_get(url: str, timeout: int):
        captured.append(url)
        return FakeResponse()

    monkeypatch.setattr("requests.get", fake_get)

    payload = fetch_sivira_workbook(date(2024, 5, 21))

    assert payload == b"example"
    assert captured == ["https://docsivira.isciii.es/excel/tablas_informe_SiVIRA_202421.xlsx"]


def test_inspect_sivira_workbook_lists_sheet_headers() -> None:
    raw_xlsx = _build_sivira_workbook(
        sheet_name="Tasa_IRA_AP_tempo",
        week_code="202421",
        rate_column="tasa_ira_pond",
        rate_value="123.45",
        season_column="Temporada",
        season_value="2023-2024",
    )

    inspection = inspect_sivira_workbook(raw_xlsx, preview_rows=1)

    assert inspection
    target = next(item for item in inspection if item["sheet_name"] == "Tasa_IRA_AP_tempo")
    assert target["header"][:2] == ["ano_semana", "tasa_ira_pond"]


def test_air_quality_extractor_reuses_year_payload_within_instance(monkeypatch) -> None:
    raw_air = (FIXTURES / "air_quality_daily_sample.csv").read_text(encoding="utf-8")
    fetch_calls: list[int] = []

    def fake_fetch(year: int) -> str:
        fetch_calls.append(year)
        return raw_air

    monkeypatch.setattr("dtc_project.extractors.air_quality.fetch_miteco_air_csv", fake_fetch)

    extractor = AirQualityExtractor()
    execution_ts = datetime(2025, 1, 6, 9, 0, 0)

    extractor.extract(
        ExtractionRequest(source="air_quality", logical_date=date(2025, 1, 6), mode="backfill", execution_ts=execution_ts)
    )
    extractor.extract(
        ExtractionRequest(source="air_quality", logical_date=date(2025, 1, 7), mode="backfill", execution_ts=execution_ts)
    )

    assert fetch_calls == [2025]


def test_fetch_miteco_air_csv_uses_catalog_resource_for_historical_year(monkeypatch) -> None:
    class FakeResponse:
        def __init__(self, *, json_payload=None, content: bytes = b"") -> None:
            self._json_payload = json_payload
            self.content = content

        def raise_for_status(self) -> None:
            return None

        def json(self):
            return self._json_payload

    responses = [
        FakeResponse(
            json_payload={
                "result": {
                    "resources": [
                        {"name": "datos diarios 2023", "format": "CSV", "url": "https://example.com/miteco-2023.csv"}
                    ]
                }
            }
        ),
        FakeResponse(
            content=(
                "provincia,municipio,estacion,magnitud,punto muestreo,anno,mes,d01\n"
                "28,079,004,08,28079004_8_8,2023,1,12\n"
            ).encode("utf-8")
        ),
    ]

    calls: list[dict] = []

    def fake_get(*args, **kwargs):
        calls.append(kwargs)
        return responses.pop(0)

    monkeypatch.setattr("requests.get", fake_get)

    fetched = fetch_miteco_air_csv(2023)

    assert fetched is not None
    assert "provincia,municipio" in fetched
    assert "verify" not in calls[0]
    assert "verify" not in calls[1]
    assert calls[0]["headers"]["User-Agent"] == "dtc-project/1.0"


def test_fetch_aemet_metadata_requires_real_api_key(monkeypatch) -> None:
    class FakeSettings:
        aemet_api_key = "replace-me"

    monkeypatch.setattr("dtc_project.extractors.aemet.get_settings", lambda: FakeSettings())

    try:
        fetch_aemet_metadata(date(2025, 1, 6))
    except ValueError as exc:
        assert str(exc) == "DTC_AEMET_API_KEY is not configured"
    else:
        raise AssertionError("Expected ValueError for missing API key")


def test_fetch_aemet_metadata_retries_after_429_then_succeeds(monkeypatch) -> None:
    import requests

    class FakeSettings:
        aemet_api_key = "real-key"

    class FakeResponse:
        def __init__(self, status_code: int, payload: dict | None = None, retry_after: str | None = None) -> None:
            self.status_code = status_code
            self._payload = payload or {}
            self.headers = {}
            if retry_after is not None:
                self.headers["Retry-After"] = retry_after

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise requests.exceptions.HTTPError(response=self)

        def json(self):
            return self._payload

    responses = [
        FakeResponse(429, retry_after="0"),
        FakeResponse(200, payload={"datos": "https://example.test/aemet-payload.json"}),
    ]
    calls: list[dict] = []
    sleeps: list[float] = []

    def fake_get(url: str, params=None, timeout: int = 60):
        calls.append({"url": url, "params": params, "timeout": timeout})
        return responses.pop(0)

    monkeypatch.setattr("dtc_project.extractors.aemet.get_settings", lambda: FakeSettings())
    monkeypatch.setattr("requests.get", fake_get)
    monkeypatch.setattr("dtc_project.extractors.aemet.time.sleep", lambda seconds: sleeps.append(seconds))

    payload = fetch_aemet_metadata(date(2025, 1, 6))

    assert payload == {"datos": "https://example.test/aemet-payload.json"}
    assert len(calls) == 2
    assert sleeps == [0.0]


def test_fetch_aemet_metadata_raises_sanitized_rate_limit_error(monkeypatch) -> None:
    import requests

    class FakeSettings:
        aemet_api_key = "super-secret-key"

    class FakeResponse:
        status_code = 429
        headers = {}

        def raise_for_status(self) -> None:
            raise requests.exceptions.HTTPError(response=self)

        def json(self):
            return {}

    def fake_get(url: str, params=None, timeout: int = 60):
        return FakeResponse()

    monkeypatch.setattr("dtc_project.extractors.aemet.get_settings", lambda: FakeSettings())
    monkeypatch.setattr("requests.get", fake_get)
    monkeypatch.setattr("dtc_project.extractors.aemet.time.sleep", lambda seconds: None)

    try:
        fetch_aemet_metadata(date(2025, 1, 6))
    except RuntimeError as exc:
        message = str(exc)
        assert "AEMET rate limit exceeded" in message
        assert "super-secret-key" not in message
        assert "api_key" not in message
    else:
        raise AssertionError("Expected sanitized RuntimeError for repeated 429 responses")
