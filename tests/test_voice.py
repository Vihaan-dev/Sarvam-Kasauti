import base64
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import urllib.error
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kasauti.voice import generate


class VoiceTests(unittest.TestCase):
    def test_success_preserves_body_audio_and_metadata(self):
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
            wav.writeframes(b"\x01\x00" * 100)
        audio = buffer.getvalue()
        body = {"text": "Hello", "output_audio_codec": "wav"}
        seen = []

        def transport(request):
            seen.append(request)
            return {
                "request_id": "req-1",
                "warnings": ["quality warning"],
                "audios": [base64.b64encode(audio).decode()],
            }

        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "take"
            result = generate(body, directory, transport=transport)
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["request_id"], "req-1")
            self.assertEqual(result["warnings"], ["quality warning"])
            self.assertEqual(seen, [body])
            self.assertEqual(json.loads((directory / "request.json").read_text()), body)
            self.assertEqual((directory / "audio.wav").read_bytes(), audio)
            self.assertEqual(json.loads((directory / "response.json").read_text()), result)
            with self.assertRaises(FileExistsError):
                generate(body, directory, transport=transport)
            self.assertEqual(len(seen), 1)

    def test_provider_failure_is_saved_without_secrets(self):
        def failure(body):
            raise urllib.error.HTTPError(
                "https://example.invalid", 422, "private-secret", {}, None
            )

        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "failed"
            result = generate({"text": "Hello"}, directory, transport=failure)
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["error"]["http_status"], 422)
            self.assertFalse((directory / "audio.wav").exists())
            saved = (directory / "response.json").read_text()
            self.assertNotIn("private-secret", saved)
            self.assertEqual(json.loads(saved), result)

    def test_partial_take_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "partial"
            directory.mkdir()
            (directory / "request.json").write_text("original")
            with self.assertRaises(FileExistsError):
                generate({}, directory, transport=lambda body: self.fail("called"))
            self.assertEqual((directory / "request.json").read_text(), "original")

    def test_malformed_audio_is_a_failed_take(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / "bad"
            result = generate(
                {},
                directory,
                transport=lambda body: {
                    "request_id": "bad-1",
                    "warnings": ["retained"],
                    "audios": ["!!!"],
                },
            )
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["request_id"], "bad-1")
            self.assertEqual(result["warnings"], ["retained"])
            self.assertFalse((directory / "audio.wav").exists())


if __name__ == "__main__":
    unittest.main()
