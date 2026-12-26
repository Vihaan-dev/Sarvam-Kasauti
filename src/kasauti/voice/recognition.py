"""Recognition adapters; callers own accounting and result persistence.

Injected Saaras transports receive a urllib Request and return a decoded dict.
No retries are performed. Whisper uses a single cached-model subprocess per run.
"""
from __future__ import annotations

import atexit
import json
import os
import selectors
from pathlib import Path
import subprocess
import threading
import urllib.error
import urllib.request
import uuid


class RecognitionError(RuntimeError):
    """A sanitized provider/decoder failure with optional HTTP status."""

    def __init__(self, message: str, *, http_status: int | None = None):
        super().__init__(message)
        self.http_status = http_status


def transcribe(wav: Path, language: str, *, transport=None) -> dict:
    """Return the complete Saaras v3 verbatim response, without normalization."""
    key = os.environ.get("SARVAM_API_KEY", "").strip()
    if not key:
        raise RecognitionError("SARVAM_API_KEY is missing")
    if not language or any(c in language for c in "\r\n"):
        raise RecognitionError("Invalid recognition language")
    try:
        audio = Path(wav).read_bytes()
    except OSError:
        raise RecognitionError("Cannot read recognition audio") from None
    boundary = uuid.uuid4().hex
    parts = [
        (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
         f'\r\n\r\n{value}\r\n').encode()
        for name, value in (("model", "saaras:v3"), ("mode", "verbatim"),
                            ("language_code", language))
    ]
    parts.extend([
        (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
         'filename="take.wav"\r\nContent-Type: audio/wav\r\n\r\n').encode(),
        audio, f'\r\n--{boundary}--\r\n'.encode(),
    ])
    request = urllib.request.Request(
        "https://api.sarvam.ai/speech-to-text", data=b"".join(parts),
        headers={"api-subscription-key": key,
                 "Content-Type": "multipart/form-data; boundary=" + boundary},
        method="POST",
    )
    try:
        if transport is None:
            with urllib.request.urlopen(request, timeout=95) as response:
                result = json.load(response)
        else:
            result = transport(request)
    except urllib.error.HTTPError as error:
        raise RecognitionError("Saaras HTTP request failed", http_status=error.code) from None
    except Exception:
        raise RecognitionError("Saaras request failed") from None
    if (not isinstance(result, dict) or not isinstance(result.get("transcript"), str)
            or not isinstance(result.get("request_id"), str)):
        raise RecognitionError("Invalid Saaras response")
    return result


# Passing an existing filename to load_model prevents Whisper's download branch.
# This child is deliberately compatible with the system Python, independent of
# the Python 3.12 parent environment. Its stdout is a JSON-lines protocol only.
_DECODER = r'''
import contextlib, json, os, pathlib, sys
try:
    with contextlib.redirect_stdout(sys.stderr):
        import whisper, torch
        torch.set_num_threads(3)
        weights = pathlib.Path(os.path.expanduser('~/.cache/whisper/base.pt'))
        if not weights.is_file():
            raise RuntimeError('cached base weights unavailable')
        model = whisper.load_model(str(weights), device='cpu')
except Exception:
    print(json.dumps({'error': 'Local Whisper initialization failed'}), flush=True)
    sys.exit(1)
for line in sys.stdin:
    try:
        item = json.loads(line)
        with contextlib.redirect_stdout(sys.stderr):
            result = model.transcribe(item['wav'], language=item['language'],
                fp16=False, temperature=0, condition_on_previous_text=False,
                word_timestamps=True)
        print(json.dumps({'text': result['text']}), flush=True)
    except Exception:
        print(json.dumps({'error': 'Local Whisper decoding failed'}), flush=True)
'''
_process = None
_lock = threading.Lock()


def _close_decoder():
    global _process
    process, _process = _process, None
    if process is not None:
        try:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        finally:
            for stream in (process.stdin, process.stdout):
                if stream is not None:
                    stream.close()


atexit.register(_close_decoder)


def _await_decode(stream, stopped, timeout):
    """Wake to observe cancellation even if the child stops producing output."""
    import time
    import io

    if isinstance(stream, io.StringIO):
        return stream.readline()
    end = time.monotonic() + timeout
    with selectors.DefaultSelector() as selector:
        selector.register(stream, selectors.EVENT_READ)
        while not stopped():
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Local decoder deadline")
            if selector.select(min(remaining,.25)):
                return stream.readline()
    raise InterruptedError("Search cancelled")


def whisper_local(wav: Path, language: str, *, stopped=lambda: False, timeout=90) -> str:
    """Decode using cached base weights only; retain the model across calls."""
    global _process
    language = language.split("-", 1)[0].lower()
    if not language or not language.isalpha():
        raise RecognitionError("Invalid recognition language")
    wav = Path(wav).resolve()
    if not wav.is_file():
        raise RecognitionError("Cannot read recognition audio")
    with _lock:
        try:
            if _process is None or _process.poll() is not None:
                _close_decoder()
                _process = subprocess.Popen(
                    [os.getenv("KASAUTI_WHISPER_PYTHON","/usr/bin/python3"), "-u", "-c", _DECODER],
                    env={k:v for k,v in os.environ.items() if k != "SARVAM_API_KEY"},
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                    bufsize=1,
                )
            _process.stdin.write(json.dumps({"wav": str(wav), "language": language}) + "\n")
            _process.stdin.flush()
            result = json.loads(_await_decode(_process.stdout, stopped, timeout))
            if not isinstance(result, dict) or not isinstance(result.get("text"), str):
                raise ValueError("invalid response")
            return result["text"]
        except Exception:
            _close_decoder()
            raise RecognitionError("Local Whisper decoding failed (cached base weights required)") from None
