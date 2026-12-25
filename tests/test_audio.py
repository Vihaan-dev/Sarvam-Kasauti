"""Synthetic controls only; no provider access or saved private recordings."""

from array import array
import hashlib
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import wave

from kasauti.evaluation import measure


class AudioTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "signal.wav"

    def write(self, samples, rate=8000, channels=1, width=2):
        pcm = array("h", samples)
        if sys.byteorder != "little":
            pcm.byteswap()
        with wave.open(str(self.path), "wb") as wav:
            wav.setparams((channels, width, rate, 0, "NONE", ""))
            wav.writeframes(pcm.tobytes())
        return pcm.tobytes()

    def tone(self, count=1600, amplitude=12000):
        return [round(amplitude * math.sin(2 * math.pi * 200 * i / 8000)) for i in range(count)]

    def test_pause_edges_hash_and_units(self):
        tone = self.tone()
        pcm = self.write([0] * 2400 + tone + [0] * 800 + tone + [0] * 800)
        before = self.path.read_bytes()
        result = measure(self.path)
        self.assertEqual(result["duration_ms"], 900)
        self.assertEqual(result["active_ms"], 400)
        self.assertEqual(result["pause_ms"], 100)
        self.assertEqual(result["pause_start_ms"], 500)
        self.assertEqual(result["sample_rate"], 8000)
        self.assertEqual(result["pcm_sha256"], hashlib.sha256(pcm).hexdigest())
        self.assertAlmostEqual(result["level_dbfs"], -11.74, places=1)
        self.assertEqual(result["peak"], 12000)
        self.assertFalse(result["abrupt_end"])
        self.assertEqual(result["clipping_ms"], 0)
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(result, measure(self.path))

    def test_quiet_and_near_empty(self):
        for samples in (
            [0] * 8000,
            self.tone(8000, 10),
            self.tone(160),
            [0] * 8000 + self.tone(160) + [0] * 8000,
        ):
            with self.subTest(length=len(samples)):
                self.write(samples)
                result = measure(self.path)
                for key in ("active_ms", "pause_ms", "pause_start_ms", "level_dbfs"):
                    self.assertIsNone(result[key])
                self.assertFalse(result["abrupt_end"])

    def test_clipping_both_rails_and_isolated_peak(self):
        for rail in (-32768, 32767):
            self.write(self.tone() + [rail] * 80 + [0] * 800)
            result = measure(self.path)
            self.assertEqual(result["clipping_ms"], 10)
            self.assertEqual(result["clipping_start_ms"], 200)
        self.write(self.tone() + [32767] + self.tone() + [0] * 800)
        self.assertEqual(measure(self.path)["clipping_ms"], 0)
        self.assertIsNone(measure(self.path)["clipping_start_ms"])

    def test_hard_cut_and_clean_fade(self):
        signal = self.tone(3200)
        signal[-1] = 12000
        self.write(signal)
        self.assertTrue(measure(self.path)["abrupt_end"])
        for i in range(400):
            signal[-400 + i] = round(signal[-400 + i] * (399 - i) / 399)
        self.write(signal)
        self.assertFalse(measure(self.path)["abrupt_end"])
        self.assertEqual(measure(self.path)["pause_ms"], 0)

    def test_merge_short_dropout(self):
        self.write(self.tone() + [0] * 160 + self.tone() + [0] * 800)
        self.assertEqual(measure(self.path)["pause_ms"], 0)

    def test_partial_window_and_other_rate(self):
        self.write(self.tone(8821) + [0] * 441, rate=22050)
        result = measure(self.path)
        self.assertEqual(result["duration_ms"], 420)
        self.assertLessEqual(result["active_ms"], result["duration_ms"])
        self.assertFalse(result["abrupt_end"])

    def test_reject_bad_audio(self):
        self.write(self.tone())
        valid = self.path.read_bytes()
        odd = bytearray(valid[:-1])
        struct.pack_into("<I", odd, 4, len(odd) - 8)
        struct.pack_into("<I", odd, 40, len(odd) - 44)
        for raw in (b"bad wav", valid[:-10], bytes(odd), valid + b"x"):
            self.path.write_bytes(raw)
            with self.assertRaises(ValueError):
                measure(self.path)
        for samples, channels, width in (([], 1, 2), ([1] * 800, 2, 2), ([1] * 800, 1, 1)):
            self.write(samples, channels=channels, width=width)
            with self.assertRaises(ValueError):
                measure(self.path)


if __name__ == "__main__":
    unittest.main()
