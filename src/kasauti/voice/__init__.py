"""Immutable local TTS takes; injected transports receive a plain provider body.

A transport is a callable ``transport(body) -> dict`` returning the Sarvam JSON
response (base64 WAV in ``audios[0]``). Failures are returned and persisted;
existing directories, including incomplete takes, raise FileExistsError.
"""

from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request
import wave

__all__ = ["generate"]


def _write(path: Path, value: bytes) -> None:
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("xb") as stream:
        stream.write(value)
    temporary.rename(path)


def _json(path: Path, value: object) -> None:
    _write(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


def _check_body(value: object) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).lower().replace("-", "_")
            if any(
                word in normalized
                for word in (
                    "secret",
                    "password",
                    "token",
                    "api_key",
                    "subscription_key",
                    "authorization",
                )
            ):
                raise ValueError("Credentials must not appear in the provider body")
            _check_body(child)
    elif isinstance(value, list):
        for child in value:
            _check_body(child)


def _rest(body: dict) -> dict:
    key = os.environ.get("SARVAM_API_KEY")
    if not key:
        raise RuntimeError("Missing server credential")
    request = urllib.request.Request(
        "https://api.sarvam.ai/text-to-speech",
        data=json.dumps(body).encode(),
        headers={"api-subscription-key": key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=95) as response:
        return json.load(response)


def generate(body: dict, directory: Path, *, transport=None) -> dict:
    """Save one attempt in a new directory and return its response metadata.

    ``seconds`` measures elapsed generation and decoding time, not WAV duration.
    No retries are made. Error messages exclude provider payloads and exception
    text, which may contain credentials. Input/ownership errors raise directly.
    """
    if not isinstance(body, dict):
        raise TypeError("body must be a dict")
    _check_body(body)
    # Snapshot before claiming the directory, rejecting non-JSON input first.
    request_body = json.loads(json.dumps(body))
    request_body.setdefault("output_audio_codec", "wav")
    if request_body["output_audio_codec"] != "wav":
        raise ValueError("Only WAV output is supported")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    result = {"request_id": None, "warnings": [], "seconds": 0.0, "status": "failed"}
    try:
        _json(directory / "request.json", request_body)
        response = (transport or _rest)(request_body)
        result["request_id"] = response.get("request_id")
        result["warnings"] = response.get("warnings") or []
        data = base64.b64decode(response["audios"][0], validate=True)
        # Check the requested container without changing the original bytes.
        with wave.open(io.BytesIO(data), "rb") as wav:
            if wav.getnframes() <= 0:
                raise ValueError("Empty WAV")
            expected = wav.getnframes() * wav.getnchannels() * wav.getsampwidth()
            if len(wav.readframes(wav.getnframes())) != expected:
                raise ValueError("Truncated WAV")
        _write(directory / "audio.wav", data)
        result["status"] = "ok"
    except Exception as error:
        # Never serialize exception strings, HTTP response bodies or headers.
        result["error"] = {"type": type(error).__name__}
        if isinstance(error, urllib.error.HTTPError):
            result["error"]["http_status"] = error.code
    result["seconds"] = round(time.monotonic() - started, 6)
    _json(directory / "response.json", result)
    return result
