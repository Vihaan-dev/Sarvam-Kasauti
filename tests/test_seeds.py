import json
import unittest

from kasauti.search import design


class SeedTests(unittest.TestCase):
    def test_holdouts(self):
        rows = design("The code is one two three four five six.")
        indexed = {row["text"]: row for row in rows}
        for payload in (
            "1 1 1 1 1 1",
            "one one one one one one",
            "one one one, one one one",
            "one two three four five six",
        ):
            self.assertIn("The code is " + payload + ".", indexed)
        self.assertEqual(rows[0]["expected_digits"], "123456")
        stress = indexed["The code is one one one one one one."]
        self.assertEqual(stress["expected_digits"], "111111")
        self.assertEqual(stress["intent"], "stress")
        self.assertEqual(stress["eligible_checks"], [])

    def test_inference_and_zeroes(self):
        for text, expected in [
            ("Your OTP is 001204.", "001204"),
            ("Mera PIN zero four zero seven hai.", "0407"),
            ("Aapka code hai 0 0 4 2.", "0042"),
            ("PIN: 004-207", "004207"),
            ("The code is nine, zero, two.", "902"),
        ]:
            with self.subTest(text=text):
                rows = design(text)
                self.assertEqual(rows[0]["expected_digits"], expected)
                for row in rows:
                    if row["intent"] == "preserve":
                        self.assertEqual(row["expected_digits"], expected)

    def test_ambiguous_or_unmarked(self):
        for text in (
            "Meet me tomorrow",
            "There are 123 apples.",
            "The code is twelve.",
            "The code is 123 or 456.",
            "OTP 123 and PIN 456.",
            "Use code 123, expires in 5 minutes.",
            "The code is not 123.",
            "The code is 1.5.",
            "The code is 123abc",
            "After two attempts the code is 123.",
        ):
            with self.subTest(text=text):
                rows = design(text)
                self.assertIsNone(rows[0]["expected_digits"])
                self.assertGreater(len(rows), 1)
                self.assertTrue(all(r["expected_digits"] is None for r in rows))
                self.assertTrue(all(r["intent"] != "stress" for r in rows))

    def test_schema_lineage_and_determinism(self):
        text = "The code is one two three four five six."
        rows = design(text)
        self.assertEqual(rows, design(text))
        self.assertEqual(json.loads(json.dumps(rows)), rows)
        self.assertEqual(rows[0]["text"], text)
        self.assertIsNone(rows[0]["parent_id"])
        ids = set()
        for row in rows:
            self.assertEqual(
                set(row),
                {
                    "id",
                    "parent_id",
                    "text",
                    "edit",
                    "intent",
                    "expected_digits",
                    "eligible_checks",
                },
            )
            if row["parent_id"] is not None:
                self.assertIn(row["parent_id"], ids)
            self.assertNotIn(row["id"], ids)
            ids.add(row["id"])
            self.assertTrue(set(row["eligible_checks"]) <= {"timing", "level", "pause"})
        self.assertEqual(len({r["text"] for r in rows}), len(rows))
        lengths = [
            len(r["expected_digits"])
            for r in rows
            if r["edit"].startswith("repeated digit words length")
        ]
        self.assertEqual(lengths, [3, 6, 9])

    def test_grouping_and_empty(self):
        rows = design("The code is zero one two three.")
        for row in rows:
            if "grouped" in row["edit"]:
                self.assertNotIn("pause", row["eligible_checks"])
                self.assertNotIn("timing", row["eligible_checks"])
        self.assertEqual(len(design("")), 1)
        self.assertEqual(design("  ")[0]["text"], "  ")
        with self.assertRaises(TypeError):
            design(None)


if __name__ == "__main__":
    unittest.main()
