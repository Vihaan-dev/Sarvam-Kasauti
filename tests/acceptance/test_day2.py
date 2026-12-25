"""Day 2 persistence and scoring acceptance; all audio and transport are local."""

import base64
import io
import json
import math
from pathlib import Path
import struct
import tempfile
import unittest
import urllib.error
import wave
from unittest.mock import patch

from kasauti.contracts import Voice
from kasauti.experiment import capture, replay
from kasauti.evidence import compare


def wav_bytes(*, amplitude=8000, seconds=0.6, channels=1):
    stream = io.BytesIO()
    samples = [
        round(amplitude * math.sin(2 * math.pi * 233 * i / 8000))
        for i in range(round(8000 * seconds))
    ]
    with wave.open(stream, "wb") as wav:
        wav.setparams((channels, 2, 8000, 0, "NONE", "not compressed"))
        wav.writeframes(b"".join(struct.pack("<h", s) * channels for s in samples))
    return stream.getvalue()


def response(audio=None):
    return dict(
        request_id="fake-local",
        warnings=["local warning"],
        audios=[base64.b64encode(wav_bytes() if audio is None else audio).decode()],
    )


def take(name, *, status="ok", pcm=None, active=1000, pause=0, level=-20):
    return dict(
        id=name,
        status=status,
        measurements=dict(
            pcm_sha256=pcm or name,
            active_ms=active,
            pause_ms=pause,
            pause_start_ms=100 if pause else None,
            level_dbfs=level,
        ),
    )


class CaptureReplayAcceptance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "run"
        self.voice = Voice("offline-speaker", "en-IN")
        # Fail closed if a test accidentally omits the injected transport.
        self.rest = patch("kasauti.voice._rest", side_effect=AssertionError("Provider forbidden"))
        self.rest.start()
        self.addCleanup(self.rest.stop)

    def capture(self, transport, *, budget=3, count=1):
        return capture(
            self.root,
            self.voice,
            "The code is four seven two.",
            budget=budget,
            count=count,
            transport=transport,
        )

    def test_restart_retains_completed_audio_and_continues_budget(self):
        first = self.capture(lambda body: response())[0]
        saved = (self.root / "take-001/audio.wav").read_bytes()
        second = self.capture(lambda body: response())[0]
        self.assertEqual([first["id"], second["id"]], ["take-001", "take-002"])
        report = replay(Path(str(self.root)))
        self.assertEqual(report["attempts"], 2)
        self.assertEqual(report["summary"]["usable"], 2)
        self.assertEqual(report["takes"][0]["measurements"], first["measurements"])
        self.assertEqual((self.root / "take-001/audio.wav").read_bytes(), saved)

    def test_interrupted_transport_claims_slot_and_restart_skips_it(self):
        def interrupt(body):
            raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            self.capture(interrupt, budget=2)
        interrupted = replay(self.root)
        self.assertEqual(interrupted["takes"][0]["status"], "interrupted")
        self.assertEqual(interrupted["summary"]["usable"], 0)
        self.assertIsNone(interrupted["takes"][0]["audio"])
        resumed = self.capture(lambda body: response(), budget=2)
        self.assertEqual(resumed[0]["id"], "take-002")
        self.assertEqual(replay(self.root)["attempts"], 2)
        with self.assertRaisesRegex(ValueError, "budget exhausted"):
            self.capture(lambda body: self.fail("Exhausted slot called transport"), budget=2)

    def test_provider_error_persists_and_restart_uses_next_slot(self):
        calls = []

        def failure(body):
            calls.append(body)
            raise urllib.error.HTTPError(
                "https://offline.invalid", 422, "private message", {}, None
            )

        failed = self.capture(failure, count=3)[0]
        self.assertEqual(len(calls), 1)
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["error"]["http_status"], 422)
        self.assertIsNone(failed["audio"])
        self.assertEqual(failed["measurements"], {})
        self.assertNotIn("private message", (self.root / "take-001/response.json").read_text())
        self.assertEqual(replay(self.root)["takes"][0]["status"], "failed")
        self.assertEqual(self.capture(lambda body: response())[0]["id"], "take-002")
        self.assertEqual(replay(self.root)["summary"]["usable"], 1)

    def test_replay_rejects_changed_request(self):
        self.capture(lambda body: response())
        request = self.root / "take-001/request.json"
        body = json.loads(request.read_text())
        body["text"] = "corrupted request"
        request.write_text(json.dumps(body))
        with self.assertRaisesRegex(ValueError, "Changed request"):
            replay(self.root)

    def test_replay_rejects_invalid_request_json(self):
        self.capture(lambda body: response())
        (self.root / "take-001/request.json").write_text("{")
        with self.assertRaises(json.JSONDecodeError):
            replay(self.root)

    def test_changed_settings_cannot_resume(self):
        self.capture(lambda body: response())
        with self.assertRaisesRegex(ValueError, "settings or budget changed"):
            self.capture(lambda body: self.fail("Changed job called transport"), budget=4)

    def test_stereo_audio_is_saved_but_not_measurement_eligible(self):
        item = self.capture(lambda body: response(wav_bytes(channels=2)))[0]
        self.assertEqual(item["status"], "invalid_audio")
        self.assertIsNone(item["audio"])
        self.assertEqual(item["measurements"], {})
        self.assertEqual(replay(self.root)["summary"]["usable"], 0)

    def test_quiet_and_short_audio_suppress_comparison(self):
        for audio in (wav_bytes(amplitude=1), wav_bytes(seconds=0.08)):
            with self.subTest(audio_length=len(audio)):
                item = self.capture(lambda body: response(audio))[0]
                self.assertEqual(item["status"], "ok")
                for key in ("active_ms", "pause_ms", "level_dbfs"):
                    self.assertIsNone(item["measurements"][key])
                self.assertEqual(
                    compare([item], [take("edited", active=10000)], ["timing", "pause", "level"]),
                    [],
                )


class EvidenceAcceptance(unittest.TestCase):
    def test_explicit_eligibility_suppresses_intentional_changes(self):
        controls = [take("c")]
        edited = [take("e", active=10000, pause=2000, level=0)]
        self.assertEqual(compare(controls, edited, []), [])
        findings = compare(controls, edited, ["pause"])
        self.assertEqual([f["signal"] for f in findings], ["pause"])
        self.assertEqual(findings[0]["score"], 8)
        self.assertEqual(findings[0]["regions_ms"]["e"], [100, 2100])

    def test_failed_audio_and_null_values_never_score(self):
        self.assertEqual(compare([take("c")], [take("bad", status="failed")], ["pause"]), [])
        self.assertEqual(
            compare([take("bad", status="invalid_audio")], [take("e")], ["pause"]), []
        )
        self.assertEqual(compare([take("c")], [take("null", pause=None)], ["pause"]), [])

    def test_duplicate_pcm_cannot_supply_three_controls(self):
        controls = [take(str(i), pcm="same") for i in range(3)]
        finding = compare(controls, [take("e", pause=1000)], ["pause"])[0]
        self.assertEqual(finding["control_take_ids"], ["0"])
        self.assertEqual(finding["status"], "collect_controls")
        controls = [take(str(i)) for i in range(3)]
        self.assertEqual(
            compare(controls, [take("e", pause=1000)], ["pause"])[0]["status"], "replay"
        )

    def test_matched_control_variability_suppresses_score(self):
        controls = [take("a", pause=0), take("b", pause=1000), take("c", pause=2000)]
        finding = compare(controls, [take("e", pause=3000)], ["pause"])[0]
        self.assertEqual(finding["score"], 2)
        self.assertEqual(finding["status"], "ordinary")
        clean = compare([take("c")], [take("e")], ["timing", "pause", "level"])
        self.assertTrue(all(f["score"] == 0 and f["status"] == "ordinary" for f in clean))
