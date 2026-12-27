from pydantic import BaseModel

from app.venues.registry import DATA_SOURCE_LABELS, DataSource, SourceConfidence, VenueProfile


class VenueOut(BaseModel):
    code: str
    display_name: str
    data_source: DataSource
    data_source_label: str
    source_confidence: SourceConfidence
    is_proxy: bool
    option_underlyings: list[str]
    evidence_doc: str
    note: str

    @classmethod
    def from_profile(cls, v: VenueProfile) -> "VenueOut":
        return cls(
            code=v.code,
            display_name=v.display_name,
            data_source=v.data_source,
            data_source_label=DATA_SOURCE_LABELS[v.data_source],
            source_confidence=v.source_confidence,
            is_proxy=v.is_proxy,
            option_underlyings=list(v.option_underlyings),
            evidence_doc=v.evidence_doc,
            note=v.note,
        )
