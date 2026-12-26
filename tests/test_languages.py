import unittest

from kasauti.languages import adapt_seed, readback_digits


class LanguageTests(unittest.TestCase):
    def test_native_roundtrip(self):
        for text in ('आपका कोड है एक दो तीन चार पाँच छह।',
                     'ನಿಮ್ಮ ಕೋಡ್ ಒಂದು ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು.'):
            template, restore = adapt_seed(text)
            self.assertEqual(template, 'The code is one two three four five six.')
            self.assertEqual(restore(template), text)
            self.assertEqual(readback_digits(restore('The code is zero zero seven.')), '007')
            self.assertEqual(readback_digits(restore('The code is 0 0 7.')), '007')

    def test_spellings_and_mixing(self):
        for text, expected in (
            ('कोड जीरो शून्य one पांच छः।', '00156'),
            ('ಕೋಡ್ ಶೂನ್ಯ ಸೊನ್ನೆ two ಒಂಭತ್ತು.', '0029'),
            ('Your code is ००೪2 seven.', '00427'),
            ('ಓಟಿಪಿ ಜೀರೋ ಒನ್ ಟು.', '012'),
        ):
            self.assertEqual(readback_digits(text), expected)

    def test_leading_zeros_and_formatting(self):
        template, restore = adapt_seed('ನಿಮ್ಮ ಕೋಡ್ ೦೦೪೨೦೭.')
        self.assertEqual(template, 'The code is zero zero four two zero seven.')
        self.assertEqual(restore('The code is zero zero, four\ntwo zero seven?'),
                         'ನಿಮ್ಮ ಕೋಡ್ ಸೊನ್ನೆ ಸೊನ್ನೆ, ನಾಲ್ಕು\nಎರಡು ಸೊನ್ನೆ ಏಳು?')

    def test_abstains(self):
        for text in ('code one sorry two', 'कोड एक या दो', 'ಕೋಡ್ ಒಂದು ಅಲ್ಲ ಎರಡು',
                     'code one and pin two', 'room 2 code 123', 'one then two', 'one. two', 'एक। दो'):
            self.assertIsNone(readback_digits(text))
            self.assertIsNone(adapt_seed(text))
        for text in ('hello', 'The code is one two.', 'आपका कोड है बारह।'):
            self.assertIsNone(adapt_seed(text))

    def test_context_preserved(self):
        _, restore = adapt_seed('आपका कोड है पांच छः।')
        self.assertEqual(restore('The code is five, five?'), 'आपका कोड है पाँच, पाँच?')
        with self.assertRaises(ValueError):
            restore('different context')


if __name__ == '__main__':
    unittest.main()
