import json
from pathlib import Path
import tempfile
import unittest
import wave

from kasauti.contracts import Voice
from kasauti.experiment import archive


class OfflineRun(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)
        self.seed = "Your code is zero one seven."
        voice = Voice("sample", "en-IN")
        fixture = dict(
            speaker=voice.speaker,
            model=voice.model,
            language_code=voice.language_code,
            seed=self.seed,
            arms=[dict(text=self.seed, takes=["read1"])],
        )
        self.manifest = self.path / "fixture.json"
        self.manifest.write_text(json.dumps(fixture))
        self.meta = self.path / "read1.json"
        self.meta.write_text(
            json.dumps(dict(body=voice.request(self.seed), request_id="fake", warnings=["check"]))
        )
        with wave.open(str(self.path / "read1.wav"), "wb") as out:
            out.setparams((1, 2, 8000, 0, "NONE", ""))
            out.writeframes(bytes([0, 24, 0, 232]) * 4000)

    def run_saved(self, reviews=None):
        return archive(self.manifest, self.path, self.seed, reviews)

    def test_disagreement_and_readback(self):
        first = self.run_saved()["takes"][0]
        self.assertEqual(first["warnings"], ["check"])
        key = first["measurements"]["pcm_sha256"]
        self.assertEqual(first["evidence"]["expected"], "017")
        self.assertFalse(first["transcripts"])
        (self.path / "read1.stt.json").write_text(json.dumps({"transcript": "017"}))
        (self.path / "read1.whisper.json").write_text(json.dumps({"text": "07"}))
        checked = self.run_saved({key: {"a": "017", "b": "017"}})["takes"][0]["evidence"]
        self.assertEqual(checked["status"], "recognizers_disagree")
        self.assertEqual(checked["review"], "recognition_error_likely")
        with self.assertRaises(ValueError):
            self.run_saved({"stale": {"a": "07"}})

    def test_wrong_settings_are_rejected(self):
        info = json.loads(self.meta.read_text())
        info["body"]["speaker"] = "different"
        self.meta.write_text(json.dumps(info))
        with self.assertRaises(ValueError):
            self.run_saved()

    def test_no_matching_audio(self):
        with self.assertRaises(ValueError):
            archive(self.manifest, self.path, "Other text.")


if __name__ == "__main__":
    unittest.main()
