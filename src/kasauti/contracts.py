"""Shared JSON records. Case lineage is independent of provider request IDs."""

from typing import Literal, TypedDict, NotRequired
from dataclasses import dataclass, asdict


class Seed(TypedDict):
    id: str
    parent_id: str | None
    text: str
    edit: str
    intent: Literal["control", "preserve", "stress"]
    expected_digits: str | None
    fact_type: NotRequired[str]
    eligible_checks: list[str]


@dataclass(frozen=True)
class Voice:
    speaker: str
    language_code: str
    model: str = "bulbul:v4-pro"
    output_audio_codec: str = "wav"

    def request(self, text: str) -> dict:
        if not text.strip() or len(text) > 500:
            raise ValueError("Use 1–500 characters for a Pro request.")
        if not self.speaker.strip() or not self.language_code.strip():
            raise ValueError("Specify a speaker and language code.")
        return dict(asdict(self), text=text)


class Take(TypedDict):
    id: str
    case_id: str
    request_id: str | None
    status: str
    audio: str | None
    warnings: list
    measurements: dict
    transcripts: dict
    evidence: dict
    error: str | dict | None


class Finding(TypedDict):
    signal: str
    control_take_ids: list[str]
    edited_take_ids: list[str]
    raw_values: dict
    score: float
    status: str
    regions_ms: dict
