import unittest

from kasauti.evidence import assess, extract_code
from kasauti.search import design
from kasauti.search.triage import next_probe


def observed(case, take_id, first, second):
    return dict(
        status="ok",
        id=take_id,
        case_id=case["id"],
        measurements=dict(
            pcm_sha256=take_id, active_ms=1300, pause_ms=0, pause_start_ms=None, level_dbfs=-18
        ),
        evidence=assess(case["expected_digits"], {"a": first, "b": second}),
    )


class ReviewTests(unittest.TestCase):
    def test_digit_normalization(self):
        for phrase in ("Code is 0047.", "zero zero four seven", "० ० ४ ७", "शून्य शून्य चार सात"):
            self.assertEqual(extract_code(phrase), "0047")
        for phrase in ("", "472 sorry 479", "472 or 455", "double seven"):
            self.assertIsNone(extract_code(phrase))

    def test_listener_evidence(self):
        result = assess("006", {"a": "06", "b": "06"})
        self.assertEqual(result["status"], "shared_mismatch")
        self.assertEqual(result["review"], "pending")
        self.assertEqual(
            assess("006", {"a": "06", "b": "06"}, ["006", "006"])["review"],
            "recognition_error_likely",
        )
        self.assertEqual(
            assess("006", {"a": "06", "b": "006"}, ["06", "006"])["review"], "listeners_disagree"
        )
        self.assertEqual(
            assess("006", {"a": "06", "b": "006"}, ["06", "06"])["review"], "listener_mismatch"
        )

    def test_offline_choice_depends_on_revealed_evidence(self):
        cases = design("Your verification code is 824396.")
        seed = cases[0]
        repeated = next(
            c for c in cases if c["text"].endswith("eight eight eight eight eight eight.")
        )
        controls = [observed(seed, str(i), "824396", "824396") for i in range(3)]
        self.assertEqual(next_probe(cases, controls[:2])["case"], seed)
        hit = observed(repeated, "x", "88888", "88888")
        self.assertEqual(next_probe(cases, controls + [hit])["case"], repeated)
        # Identical PCM cannot turn one hit into repeated evidence.
        self.assertEqual(next_probe(cases, controls + [hit] * 3)["case"], repeated)
        disputed = observed(repeated, "y", "88888", "888888")
        self.assertNotEqual(next_probe(cases, controls + [disputed])["case"], repeated)
        hits = [observed(repeated, str(i + 10), "88888", "88888") for i in range(3)]
        decision = next_probe(cases, controls + hits)
        self.assertEqual(decision["case"]["expected_digits"], "888888")
        self.assertEqual(decision["case"]["parent_id"], repeated["id"])
        self.assertEqual(decision["hits"], 3)
        self.assertEqual(next_probe(cases, controls + hits), decision)
        for child in cases:
            if child["parent_id"] == repeated["id"]:
                hits.append(observed(child, child["id"], "888888", "888888"))
        reduced = next_probe(cases, controls + hits)["case"]
        self.assertEqual(reduced["expected_digits"], "88888")
        self.assertEqual(reduced["parent_id"], repeated["id"])

    def test_ambiguous_readback_and_no_leads(self):
        self.assertEqual(assess(None, {})["status"], "unscored")
        self.assertEqual(assess("002", {"a": "2"})["status"], "single_read")
        self.assertEqual(assess("002", {"a": "2", "b": "002"})["status"], "recognizers_disagree")
        cases = design("Please come in.")
        takes = [observed(c, c["id"] + str(i), "", "") for c in cases for i in range(3)]
        self.assertIsNone(next_probe(cases, takes)["case"])
