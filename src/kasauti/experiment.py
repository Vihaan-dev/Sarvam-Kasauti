"""Run and replay bounded TTS experiments using local take directories."""

import hashlib
import json
from tempfile import NamedTemporaryFile
from pathlib import Path
import re

from .contracts import Take, Voice
from .evaluation import measure
from .evidence import assess, summarize
from .search import design
from .search.triage import next_probe
from .voice import generate


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"
    )
    tmp.replace(path)


def transcripts_for(stem: Path) -> dict:
    lines = {}
    for engine, extension, field in (
        ("saaras", "stt", "transcript"),
        ("whisper", "whisper", "text"),
    ):
        file = stem.with_suffix(f".{extension}.json")
        if file.exists():
            line = read(file).get(field)
            if line and not isinstance(line, str):
                raise ValueError(f"Malformed transcript in {file.name}")
            lines[engine] = line or ""
    return lines


def record(name, case, meta, wav, transcripts, listeners=()):
    item = Take(
        id=name,
        case_id=case["id"],
        request_id=meta.get("request_id"),
        status=meta["status"],
        audio=None,
        warnings=meta.get("warnings") or [],
        measurements={},
        transcripts=transcripts,
        error=meta.get("error"),
        evidence=assess(case["expected_digits"], transcripts, listeners),
    )
    if case.get("fact_type") == "time":
        from .search.clocks import read_clock
        clock_values = {key:read_clock(line) for key,line in transcripts.items()}
        item["evidence"] = assess(case["expected_digits"], clock_values, listeners)
        item["evidence"]["kind"] = "clock"
    if item["status"] == "ok":
        try:
            item["measurements"] = measure(wav)
            item["measurements"]["wav_sha256"] = hashlib.sha256(wav.read_bytes()).hexdigest()
            item["audio"] = str(wav)
        except (ValueError, OSError) as exc:
            item.update(status="invalid_audio", error=str(exc))
    return item


def capture(directory: Path, voice: Voice, text: str, *, budget: int, count=1, transport=None):
    """Resume a single script with the original total cap. Every claimed slot costs one."""
    if not 1 <= count <= budget <= 80:
        raise ValueError("Require 1 <= count <= budget <= 80")
    body = voice.request(text)
    case = design(text)[0]
    directory.mkdir(parents=True, exist_ok=True)
    job = directory / "job.json"
    config = dict(body=body, budget=budget, case=case)
    if job.exists():
        if read(job) != config:
            raise ValueError("Run settings or budget changed. Use a new directory.")
    else:
        # Link after a complete write. Only the first claimant can install a job.
        with NamedTemporaryFile(dir=directory, delete=False, mode="w", encoding="utf8") as stream:
            json.dump(config, stream, ensure_ascii=False)
        temporary = Path(stream.name)
        try:
            job.hardlink_to(temporary)
        except FileExistsError:
            if read(job) != config:
                raise ValueError("Run settings or budget changed. Use a new directory.")
        finally:
            temporary.unlink()
    results = []
    for number in range(1, budget + 1):
        folder = directory / f"take-{number:03d}"
        if folder.exists():
            continue
        try:
            meta = generate(body, folder, transport=transport)
        except FileExistsError:
            continue
        item = record(folder.name, case, meta, folder / "audio.wav", {})
        save(folder / "take.json", item)
        results.append(item)
        if item["status"] != "ok" or len(results) == count:
            break
    if not results:
        raise ValueError("Generation budget exhausted. Replay the existing run offline.")
    return results


def replay(directory):
    config = read(directory / "job.json")
    body = config["body"]
    if config["case"] != design(body["text"])[0]:
        raise ValueError("Saved script no longer matches its case.")
    rows = []
    for i in range(1, config["budget"] + 1):
        folder = directory / f"take-{i:03d}"
        if not folder.exists():
            continue
        if not (folder / "response.json").exists():
            meta = dict(status="interrupted", error="No response persisted")
        else:
            if read(folder / "request.json") != config["body"]:
                raise ValueError(f"Changed request in {folder.name}")
            meta = read(folder / "response.json")
        transcripts = transcripts_for(folder / "audio")
        item = record(folder.name, config["case"], meta, folder / "audio.wav", transcripts)
        if (folder / "take.json").exists():
            prior = read(folder / "take.json")
            if prior["measurements"].get("wav_sha256") != item["measurements"].get("wav_sha256"):
                raise ValueError(f"Changed audio in {folder.name}")
        rows.append(item)
    return dict(config=config, takes=rows, attempts=len(rows), summary=summarize(rows))


def archive(manifest, directory, seed, reviews=None):
    """Match archived takes to a design by exact request, never by recognition result."""
    reviews = {} if reviews is None else reviews
    if not isinstance(reviews, dict):
        raise ValueError("Expected a map of PCM hashes to listener entries.")
    data = read(manifest)
    voice = Voice(data["speaker"], data["language_code"], data["model"])
    candidates = design(seed)
    by_text = {c["text"]: c for c in candidates}
    takes, cases, ids = [], [], set()
    for arm in data["arms"]:
        case = by_text.get(arm["text"])
        if not case:
            continue
        cases.append(case)
        for name in arm["takes"]:
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
                raise ValueError("Invalid recording identifier")
            meta = read(directory / f"{name}.json")
            if meta["body"] != voice.request(case["text"]):
                raise ValueError(f"Provider settings differ for {name}")
            if not meta["request_id"] or meta["request_id"] in ids:
                raise ValueError(f"Missing or duplicate request for {name}")
            ids.add(meta["request_id"])
            transcripts = transcripts_for(directory / name)
            item = record(
                name, case, dict(meta, status="ok"), directory / f"{name}.wav", transcripts
            )
            if "wav_sha256" in arm:
                if item["measurements"].get("wav_sha256") != arm["wav_sha256"][name]:
                    raise ValueError(f"Saved WAV differs for {name}")
            entries = reviews.get(item["measurements"].get("pcm_sha256"), {})
            if item["measurements"].get("pcm_sha256") in reviews:
                if not isinstance(entries, dict) or any(
                    not k.strip() or not isinstance(v, str) for k, v in entries.items()
                ):
                    raise ValueError("Use one digit string per listener ID.")
                item["evidence"] = assess(
                    case["expected_digits"], transcripts, list(entries.values())
                )
            takes.append(item)
    if not takes:
        raise ValueError("No saved requests match this seed design")
    unknown = reviews.keys() - {t["measurements"].get("pcm_sha256") for t in takes}
    if unknown:
        raise ValueError("Listener responses refer to a different recording.")
    # Replay only observed rows. Visible evidence grows one take at a time.
    # The historical run used a manual order, which can differ from the recommendation.
    trace = []
    for i in range(len(takes) + 1):
        decision = next_probe(candidates, takes[:i])
        if (
            not trace
            or decision["reason"] != trace[-1]["reason"]
            or decision["case"] != trace[-1]["case"]
        ):
            trace.append(dict(after=i, **decision))
    groups = {}
    for c in cases:
        subset = [t for t in takes if t["case_id"] == c["id"]]
        groups[c["edit"]] = summarize(subset)
    return dict(
        source="saved",
        decisions=trace,
        next_probe=decision,
        seed=seed,
        settings=voice.request(seed),
        cases=cases,
        takes=takes,
        summary=groups,
        design_size=len(candidates),
        matched_cases=len(cases),
    )
