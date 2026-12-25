"""Offline descriptive measurements for mono PCM16 WAV files.

Peak is in PCM integer units. Clipping reports the longest exact-rail run,
with a one millisecond minimum. Abrupt endings are candidates, not diagnoses.
Unreliable quiet/near-empty audio has null active, pause and level measures.
"""

from array import array
import hashlib
import io
import math
from pathlib import Path
import statistics
import struct
import sys
import wave

__all__ = ["measure"]


def measure(path: Path) -> dict:
    """Measure a complete mono PCM16 RIFF/WAV without modifying its bytes."""
    raw = path.read_bytes()
    if (
        len(raw) < 12
        or raw[:4] != b"RIFF"
        or raw[8:12] != b"WAVE"
        or struct.unpack_from("<I", raw, 4)[0] + 8 != len(raw)
    ):
        raise ValueError(f"{path}: malformed or truncated WAV")
    # Validate chunk boundaries too: wave can otherwise accept an odd data byte
    # or silently ignore a truncated trailing metadata chunk.
    pos = 12
    data_chunks = []
    while pos < len(raw):
        if pos + 8 > len(raw):
            raise ValueError(f"{path}: truncated WAV chunk")
        size = struct.unpack_from("<I", raw, pos + 4)[0]
        end = pos + 8 + size
        if end > len(raw):
            raise ValueError(f"{path}: truncated WAV chunk")
        if raw[pos : pos + 4] == b"data":
            data_chunks.append(size)
        pos = end + (size % 2)
    if pos != len(raw) or len(data_chunks) != 1 or data_chunks[0] % 2:
        raise ValueError(f"{path}: malformed PCM data")
    try:
        with wave.open(io.BytesIO(raw), "rb") as wav:
            rate, frames = wav.getframerate(), wav.getnframes()
            if (
                wav.getnchannels() != 1
                or wav.getsampwidth() != 2
                or wav.getcomptype() != "NONE"
                or rate < 50
            ):
                raise ValueError(f"{path}: expected mono PCM16 WAV at >=50 Hz")
            data = wav.readframes(frames)
    except (wave.Error, EOFError, struct.error) as exc:
        raise ValueError(f"{path}: invalid WAV") from exc
    if not frames or len(data) != frames * 2 or len(data) != data_chunks[0]:
        raise ValueError(f"{path}: empty or truncated WAV")
    samples = array("h", data)
    if sys.byteorder != "little":
        samples.byteswap()
    windows = []
    for i in range(math.ceil(frames * 50 / rate)):
        start, stop = round(i * rate / 50), min(frames, round((i + 1) * rate / 50))
        chunk = samples[start:stop]
        if chunk:
            power = sum(x * x for x in chunk) / len(chunk)
            windows.append((start, stop, 10 * math.log10(max(power, 1e-12) / 32768**2)))
    result = dict(
        duration_ms=round(frames * 1000 / rate),
        sample_rate=rate,
        peak=max(map(abs, samples)),
        pcm_sha256=hashlib.sha256(data).hexdigest(),
        active_ms=None,
        level_dbfs=None,
        pause_ms=None,
        pause_start_ms=None,
        clipping_ms=0,
        clipping_start_ms=None,
        abrupt_end=False,
    )
    # Exact positive/negative PCM rails; isolated peaks never count as clipping.
    best = run = 0
    best_start = 0
    for i, value in enumerate(samples):
        run = run + 1 if value in (-32768, 32767) else 0
        if run > best:
            best, best_start = run, i - run + 1
    if best >= max(3, math.ceil(rate / 1000)):
        result.update(
            clipping_ms=round(best * 1000 / rate, 3),
            clipping_start_ms=round(best_start * 1000 / rate, 3),
        )
    reference = sorted(w[2] for w in windows)[int(0.9 * len(windows))]
    active = [i for i, w in enumerate(windows) if w[2] >= reference - 32]
    active_samples = sum(windows[i][1] - windows[i][0] for i in active)
    if reference < -50 or frames / rate < 0.2 or active_samples / rate < 0.1:
        return result
    # Fill isolated 20 ms dropouts before looking for an internal gap.
    active_set = set(active)
    active_set.update(i for i in range(1, len(windows) - 1) if i - 1 in active and i + 1 in active)
    active = sorted(active_set)
    gaps = [
        (windows[right][0] - windows[left][1], windows[left][1])
        for left, right in zip(active, active[1:])
        if right > left + 1
    ]
    length, start = max(gaps, default=(0, 0))
    result.update(
        active_ms=round(sum(windows[i][1] - windows[i][0] for i in active) * 1000 / rate),
        level_dbfs=round(statistics.median(windows[i][2] for i in active), 2),
        pause_ms=round(length * 1000 / rate),
        pause_start_ms=round(start * 1000 / rate) if length else None,
    )
    tail = samples[-max(1, round(rate * 0.02)) :]
    tail_power = sum(x * x for x in tail) / len(tail)
    tail_db = 10 * math.log10(max(tail_power, 1e-12) / 32768**2)
    active_rms = 32768 * 10 ** (result["level_dbfs"] / 20)
    result["abrupt_end"] = bool(
        tail_db >= result["level_dbfs"] - 6 and abs(samples[-1]) >= max(512, active_rms * 0.5)
    )
    return result
