from __future__ import annotations

from dtc_project.extractors.aemet import AemetExtractor
from dtc_project.extractors.air_quality import AirQualityExtractor
from dtc_project.extractors.sivira import SiviraExtractor
from dtc_project.interfaces import SourceExtractor


def get_source_registry() -> dict[str, SourceExtractor]:
    extractors: list[SourceExtractor] = [AirQualityExtractor(), AemetExtractor(), SiviraExtractor()]
    return {extractor.source_name: extractor for extractor in extractors}
