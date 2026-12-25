"""Separate recognition, listener evidence and acoustic outliers."""

import re
import statistics
from collections import Counter
from unicodedata import decimal

from .contracts import Finding, Take


_DIGITS = {
    word: str(i)
    for group in (
        "zero one two three four five six seven eight nine",
        "ज़ीरो वन टू थ्री फोर फाइव सिक्स सेवन एट नाइन",
        "शून्य एक दो तीन चार पाँच छह सात आठ नौ",
    )
    for i, word in enumerate(group.split())
}
_DIGITS.update({"जीरो": "0", "फाइव": "5", "पांच": "5", "फोर": "4", "सात": "7", "छः": "6"})


def extract_code(text: str) -> str | None:
    """Narrow readback grammar. Abstain on competing numbers and corrections."""
    if not text:
        return None
    parts = re.findall(r"\d+|[a-z]+|[ऀ-ॿ]+", text.casefold().replace("।", " "))
    result = []
    ended = False
    for part in parts:
        if part in {"correction", "sorry", "actually", "double", "triple", "सुधार", "नहीं"}:
            return None
        if part.isdecimal():
            token = "".join(str(decimal(c)) for c in part)
        else:
            token = _DIGITS.get(part)
        if token is None:
            if result:
                ended = True
        elif ended:
            return None
        else:
            result.append(token)
    return "".join(result) or None


def assess(expected, transcripts, listeners=()):
    """Listeners supply separate blind digit entries. Keep uncertainty explicit."""
    reads = {engine: extract_code(line) for engine, line in transcripts.items()}
    valid = [value for value in reads.values() if value]
    result = dict(expected=expected, recovered=reads, blind_entries=list(listeners))
    if not expected:
        return dict(result, status="unscored")
    if any(not entry.isascii() or not entry.isdigit() for entry in listeners):
        raise ValueError("Blind entries must contain ASCII digits only.")
    if len(set(valid)) > 1:
        status = "recognizers_disagree"
    elif len(valid) < 2:
        status = "single_read" if valid else "unavailable"
    elif valid[0] != expected:
        status = "shared_mismatch"
    else:
        status = "matched"
    review = "pending"
    if len(set(listeners)) > 1:
        review = "listeners_disagree"
    elif len(listeners) >= 2:
        if listeners[0] != expected:
            review = "listener_mismatch"
        elif any(v != expected for v in valid):
            review = "recognition_error_likely"
        else:
            review = "listeners_match"
    return dict(result, status=status, review=review)


def compare(controls: list[Take], edited: list[Take], eligible: list[str]) -> list[Finding]:
    """Rank comparable takes. Count duplicate PCM only once within a condition."""

    def usable(takes):
        unique = {}
        for t in takes:
            if t["status"] == "ok":
                unique.setdefault(t["measurements"]["pcm_sha256"], t)
        return list(unique.values())

    controls, edited = usable(controls), usable(edited)
    findings = []
    for signal, key, minimum in (
        ("timing", "active_ms", None),
        ("pause", "pause_ms", 250),
        ("level", "level_dbfs", 2),
    ):
        if signal not in eligible:
            continue
        baseline = [t for t in controls if t["measurements"][key] is not None]
        candidates = [t for t in edited if t["measurements"][key] is not None]
        if not baseline or not candidates:
            continue
        raw = {t["id"]: t["measurements"][key] for t in baseline + candidates}
        median = statistics.median(raw[t["id"]] for t in baseline)
        floor = minimum if minimum is not None else max(20, median * 0.15)
        scale = max(floor, statistics.median(abs(raw[t["id"]] - median) for t in baseline))
        score = max(abs(raw[t["id"]] - median) / scale for t in candidates)
        regions = {}
        if signal == "pause":
            for t in baseline + candidates:
                start = t["measurements"]["pause_start_ms"]
                if start is not None:
                    regions[t["id"]] = [start, start + raw[t["id"]]]
        status = "ordinary"
        if score >= 3:
            status = "replay" if len(baseline) >= 3 else "collect_controls"
        findings.append(
            Finding(
                signal=signal,
                control_take_ids=[t["id"] for t in baseline],
                edited_take_ids=[t["id"] for t in candidates],
                raw_values=raw,
                score=round(score, 3),
                status=status,
                regions_ms=regions,
            )
        )
    return findings


def summarize(takes):
    ok = [take for take in takes if take["status"] == "ok"]
    flagged = [
        take
        for take in ok
        if take["evidence"]["status"] == "shared_mismatch"
        and take["evidence"]["review"] == "pending"
    ]
    return dict(
        takes=len(takes),
        usable=len(ok),
        warnings=sum(bool(t["warnings"]) for t in takes),
        transcript_counts=dict(Counter(t["evidence"]["status"] for t in ok)),
        review_candidates=[t["id"] for t in flagged],
        acoustic_flags=[
            t["id"]
            for t in ok
            if t["measurements"]["abrupt_end"] or t["measurements"]["clipping_ms"] >= 1
        ],
    )
