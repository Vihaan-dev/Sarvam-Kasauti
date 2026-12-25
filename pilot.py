"""Measure saved Bulbul pilot pairs locally using the Python standard library."""

import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import sys
import wave


def measure(path):
    try:
        with wave.open(str(path), 'rb') as wav:
            rate = wav.getframerate()
            frames = wav.getnframes()
            if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or rate <= 0:
                raise ValueError(f"{path}: expected mono PCM16 WAV")
            data = wav.readframes(frames)
    except (wave.Error, EOFError) as exc:
        raise ValueError(f"{path}: invalid WAV") from exc
    if not frames or len(data) != frames * 2:
        raise ValueError(f"{path}: empty or truncated WAV")

    samples = array('h', data)
    if sys.byteorder != 'little':
        samples.byteswap()
    levels = []
    for i in range(math.ceil(frames * 50 / rate)):
        start = round(i * rate / 50)
        stop = min(frames, round((i + 1) * rate / 50))
        chunk = samples[start:stop]
        if chunk:
            power = sum(x * x for x in chunk) / len(chunk)
            levels.append(10 * math.log10(max(1, power) / 32768**2))
    result = dict(duration_ms=round(frames * 1000 / rate), sample_rate=rate,
                  peak=max(map(abs, samples)), pcm_sha256=hashlib.sha256(data).hexdigest())
    reference = sorted(levels)[int(0.9 * len(levels))]
    if reference < -50:
        return dict(result, active_ms=None, level_dbfs=None, pause_ms=None, pause_start_ms=None)
    active = [i for i, level in enumerate(levels) if level >= reference - 32]
    gaps = [(right - left - 1, left + 1) for left, right in zip(active, active[1:])]
    length, start = max(gaps, default=(0, 0))
    return dict(result, active_ms=sum(min(20, result["duration_ms"] - 20*i) for i in active),
                level_dbfs=round(statistics.median(levels[i] for i in active), 2),
                pause_ms=20 * length, pause_start_ms=20 * start if length else None)


def recover(transcript, forms):
    if not transcript.strip():
        return "unavailable"
    normalized = " ".join(transcript.casefold().split())
    for form in forms:
        if re.search(r"(?<!\w)" + re.escape(form.casefold()) + r"(?!\w)", normalized):
            remaining = normalized.replace(form.casefold(), "", 1)
            if re.search(r"\d|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|fifty|नौ|पंद्रह|फोर|सेवन|टू)\b", remaining):
                return "review"
            return "present"
    return "review"


def analyze(manifest, directory):
    spec = json.loads(manifest.read_text())
    rows = []
    for pair in spec["pairs"]:
        for side in ("control", "edit"):
            stem, line = pair[side]
            for i in range(1, spec["repeats"] + 1):
                take = f"{stem}_{i}"
                meta = json.loads((directory / f"{take}.json").read_text())
                expected = dict(model=spec["model"], speaker=spec["speaker"],
                                language_code=pair["language_code"], text=line, **spec["settings"])
                if expected != meta["body"]:
                    raise ValueError(f"{take}: request differs from manifest")
                stt = directory / f"{take}.stt.json"
                transcript = json.loads(stt.read_text()).get("transcript") if stt.exists() else None
                rows.append(dict(take=take, pair=pair["name"], side=side,
                                 eligible=pair["eligible"], request_id=meta["request_id"],
                                 latency_s=round(meta["seconds"], 3),
                                 provider_warnings=meta.get("warnings") or [],
                                 transcript=transcript, expected_fact=pair["fact"],
                                 transcript_check=recover(transcript or "", pair["forms"]),
                                 audio=measure(directory / f"{take}.wav")))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--manifest", type=Path, default=Path(__file__).parent / "experiments/pilot.json")
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.manifest, args.directory), ensure_ascii=False, indent=2))
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))
