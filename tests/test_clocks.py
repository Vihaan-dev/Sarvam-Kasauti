import unittest

from kasauti.search.clocks import clock_design, read_clock


class ClockTests(unittest.TestCase):
    def test_equivalent_readbacks(self):
        for value, expected in [
            ('9:15 AM', '0915'), ('09:15', '0915'),
            ('nine fifteen a.m.', '0915'), ('nine fifteen PM', '2115'),
            ('12:00 AM', '0000'), ("twelve o'clock PM", '1200'),
            ('zero oh five', '0005'), ('twenty three fifty nine', '2359'),
            ('The train leaves at nine oh five AM.', '0905'),
            ('The train leaves at 9:15 p. m.', '2115'),
        ]:
            with self.subTest(value=value):
                self.assertEqual(read_clock(value), expected)

    def test_unsupported_and_ambiguous(self):
        for value in ['9', 'nine', '9:5', '24:00', '12:60', '00:15 AM',
                      '13:15 PM', 'one two', 'twenty four', '9:15 or 9:30',
                      'The train does not leave at 9:15 AM.',
                      'The train leaves at 9:15 AM tomorrow.', 'quarter past nine']:
            with self.subTest(value=value):
                self.assertIsNone(read_clock(value))
                self.assertEqual(clock_design(value), [])

    def test_family_expectations_lineage_and_determinism(self):
        for text in ['The train leaves at 9:15 AM.', 'Your train leaves at 12:00 PM.',
                     'The meeting starts at 23:59.', "The time is twelve o'clock AM."]:
            rows = clock_design(text)
            self.assertGreaterEqual(len(rows), 5)
            self.assertEqual(rows, clock_design(text))
            self.assertEqual(rows[0]['text'], text)
            identifiers = set()
            for row in rows:
                self.assertEqual(read_clock(row['text']), row['expected_digits'])
                self.assertEqual(len(row['expected_digits']), 4)
                if row['parent_id']:
                    self.assertIn(row['parent_id'], identifiers)
                identifiers.add(row['id'])
                if row['intent'] == 'preserve':
                    self.assertEqual(row['expected_digits'], rows[0]['expected_digits'])
                if row['intent'] == 'stress' or 'punctuation' in row['edit']:
                    self.assertEqual(row['eligible_checks'], [])
            self.assertTrue(any(row['intent'] == 'stress' for row in rows))
            self.assertTrue(any(row['intent'] == 'control' and row['parent_id'] for row in rows))
            self.assertEqual(len({r['text'] for r in rows}), len(rows))


if __name__ == '__main__':
    unittest.main()
