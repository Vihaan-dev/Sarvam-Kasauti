import json
from pathlib import Path
import tempfile
import unittest
import wave
from array import array

from pilot import analyze, measure, recover


class PilotTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "a_1.wav"

    def write_audio(self, samples):
        with wave.open(str(self.path), "wb") as f:
            f.setparams((1, 2, 8000, 0, 'NONE', ''))
            f.writeframes(array('h', samples).tobytes())

    def test_internal_gap_excludes_edges(self):
        beep = [12000, -12000] * 800
        self.write_audio([0]*2400 + beep + [0]*800 + beep + [0]*800)
        result = measure(self.path)
        self.assertEqual(result['duration_ms'], 900)
        self.assertEqual(result['active_ms'], 400)
        self.assertEqual(result['pause_ms'], 100)
        self.assertEqual(result['pause_start_ms'], 500)
        self.assertEqual(result['peak'], 12000)

    def test_quiet_audio(self):
        self.write_audio([0]*800)
        self.assertIsNone(measure(self.path)['pause_ms'])

    def test_invalid_files(self):
        self.write_audio([])
        with self.assertRaises(ValueError):
            measure(self.path)
        self.write_audio([4]*800)
        self.path.write_bytes(self.path.read_bytes()[:-10])
        with self.assertRaises(ValueError):
            measure(self.path)
        self.path.write_bytes(b'bad wav')
        with self.assertRaises(ValueError):
            measure(self.path)

    def test_digits(self):
        forms = ["four seven two", "472", "फोर सेवन टू"]
        for s in ["The code is 472.", "FOUR seven two", "कोड फोर सेवन टू"]:
            self.assertEqual(recover(s, forms), "present")
        self.assertEqual(recover("472, correction 999", forms), "review")
        self.assertEqual(recover("1472", forms), "review")
        self.assertEqual(recover("", forms), "unavailable")

    def test_saved_pair(self):
        self.write_audio([900, -900]*4000)
        original = self.path.read_bytes()
        spec = dict(model="m", speaker="s", settings={}, repeats=2, pairs=[
            dict(name="test", control=["a", "a"], edit=["b", "b"], language_code="en-IN",
                 forms=["472"], fact="472", eligible=[])])
        manifest = self.root / "pilot.json"
        manifest.write_text(json.dumps(spec))
        for stem in ("a", "b"):
            for i in (1, 2):
                take = f"{stem}_{i}"
                body = dict(model="m", speaker="s", language_code="en-IN", text=stem)
                meta = dict(body=body, request_id=take, seconds=1, warnings=["review"] if stem=="b" else [])
                (self.root / f"{take}.json").write_text(json.dumps(meta))
                (self.root / f"{take}.wav").write_bytes(original)
        first = analyze(manifest, self.root)
        self.assertEqual(first, analyze(manifest, self.root))
        self.assertEqual(len(first), 4)
        self.assertEqual(first[0]['audio'], first[1]['audio'])
        self.assertEqual(first[2]['provider_warnings'], ["review"])
        self.assertEqual(first[2]['transcript_check'], "unavailable")
        self.assertEqual(self.path.read_bytes(), original)
        meta["body"]["pace"] = 1.5
        (self.root / "b_2.json").write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, "differs"):
            analyze(manifest, self.root)
