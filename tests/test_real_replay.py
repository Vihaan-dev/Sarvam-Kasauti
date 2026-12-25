"""Optional acceptance against the private corpus on the pilot machine."""

from pathlib import Path
import unittest

from kasauti.evaluation import measure
from kasauti.experiment import archive, read


ROOT = Path(__file__).resolve().parents[1]
SWEEP = ROOT / "runs" / "sweep"


@unittest.skipUnless(SWEEP.is_dir(), "Private Pro WAVs absent")
class RealReplay(unittest.TestCase):
    def test_paired_evidence(self):
        manifest = ROOT / "fixtures" / "pair.json"
        seed = read(manifest)["seed"]
        result = archive(manifest, SWEEP, seed)
        self.assertEqual(result, archive(manifest, SWEEP, seed))
        rows = result["takes"]
        self.assertEqual(len(rows), 20)
        self.assertEqual(len({row["measurements"]["pcm_sha256"] for row in rows}), 20)
        self.assertTrue(all(row["status"] == "ok" for row in rows))
        self.assertTrue(all(row["evidence"]["review"] == "pending" for row in rows))
        self.assertEqual(
            [row["id"] for row in rows if row["evidence"]["status"] == "shared_mismatch"],
            ["hold1_3", "hold1_4", "hold2_4"],
        )
        case = result["next_probe"]["case"]
        self.assertEqual(case["expected_digits"], "11111")
        self.assertTrue(all(c["text"] != case["text"] for c in result["cases"]))
        # Independent blind confirmations of correct digits remove this lead.
        entries = {
            r["measurements"]["pcm_sha256"]: {"a": "111111", "b": "111111"}
            for r in rows
            if r["evidence"]["status"] == "shared_mismatch"
        }
        updated = archive(manifest, SWEEP, seed, entries)
        self.assertNotEqual(case, updated["next_probe"]["case"])
        self.assertEqual(sum(len(s["review_candidates"]) for s in updated["summary"].values()), 0)

    def test_sweep_audio(self):
        recordings = sorted(SWEEP.glob("*.wav"))
        self.assertGreaterEqual(len(recordings), 68)
        for f in recordings:
            with self.subTest(recording=f.name):
                self.assertGreater(measure(f)["duration_ms"], 0)
