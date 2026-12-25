import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from acceptance.test_day2 import response
from kasauti.contracts import Voice
from kasauti.experiment import capture, replay
from kasauti.search import design


class MeasurementIntegrity(unittest.TestCase):
    def test_expansions_fit_generation_limit(self):
        seed = "a" * 485 + " code is 123456"
        self.assertEqual(len(seed), 500)
        cases = design(seed)
        self.assertTrue(cases)
        for case in cases:
            Voice("demo", "en-IN").request(case["text"])

    def test_optional_sidecars_and_changed_wav_header(self):
        with TemporaryDirectory() as temp:
            root = Path(temp) / "trial"
            capture(
                root,
                Voice("demo", "en-IN"),
                "Your OTP is 0042.",
                budget=1,
                transport=lambda body: response(),
            )
            folder = root / "take-001"
            for suffix, field in [("stt", "transcript"), ("whisper", "text")]:
                (folder / f"audio.{suffix}.json").write_text(json.dumps({field: "0042"}))
            self.assertEqual(replay(root)["takes"][0]["evidence"]["status"], "matched")
            wav = folder / "audio.wav"
            content = bytearray(wav.read_bytes())
            struct.pack_into("<II", content, 24, 16000, 32000)
            wav.write_bytes(content)
            with self.assertRaisesRegex(ValueError, "audio"):
                replay(root)
