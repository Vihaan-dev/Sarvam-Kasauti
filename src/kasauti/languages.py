"""Small, conservative Hindi/Kannada code adapters; no search dependencies."""

import re
from collections.abc import Callable
from unicodedata import decimal

__all__ = ["adapt_seed", "readback_digits"]

_EN = 'zero one two three four five six seven eight nine'.split()
_HI = 'शून्य एक दो तीन चार पाँच छह सात आठ नौ'.split()
_KN = 'ಸೊನ್ನೆ ಒಂದು ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು ಏಳು ಎಂಟು ಒಂಬತ್ತು'.split()
_WORDS = {w: str(i) for words in (_EN, _HI, _KN) for i, w in enumerate(words)}
_WORDS.update({
    'पांच': '5', 'छः': '6', 'छह': '6', 'शुन्य': '0', 'जीरो': '0', 'ज़ीरो': '0',
    'ಶೂನ್ಯ': '0', 'ಒಂಭತ್ತು': '9',
    **{w: str(i) for i, w in enumerate('ಜೀರೋ ಒನ್ ಟು ತ್ರೀ ಫೋರ್ ಫೈವ್ ಸಿಕ್ಸ್ ಸೆವೆನ್ ಏಟ್ ನೈನ್'.split())},
    **{w: str(i) for i, w in enumerate('ज़ीरो वन टू थ्री फोर फाइव सिक्स सेवन एट नाइन'.split())},
})
_TOKEN = re.compile(r'\d+|[a-z]+|[\u0900-\u097f]+|[\u0c80-\u0cff]+', re.I)
_MARKERS = {'code', 'otp', 'pin', 'कोड', 'ओटीपी', 'पिन', 'ಕೋಡ್', 'ಓಟಿಪಿ', 'ಪಿನ್'}
_CORRECTIONS = {
    'sorry', 'actually', 'correction', 'correct', 'instead', 'not', 'or', 'either',
    'double', 'triple', 'nahi', 'nahin', 'नहीं', 'नही', 'नहि', 'या', 'सुधार', 'माफ',
    'ಅಲ್ಲ', 'ಇಲ್ಲ', 'ಬದಲಿಗೆ', 'ಕ್ಷಮಿಸಿ', 'ಅಥವಾ', 'ತಿದ್ದುಪಡಿ',
}


def _tokens(text):
    # Danda lies inside the Devanagari block, but is punctuation, not a word.
    return list(_TOKEN.finditer(text.casefold().replace('।', ' ').replace('॥', ' ')))


def _digit(token):
    if token.isdecimal():
        return ''.join(str(decimal(c)) for c in token)
    return _WORDS.get(token)


def readback_digits(text: str) -> str | None:
    """Recover one contiguous digit readback, abstaining on competing facts."""
    spans = _tokens(text)
    tokens = [m.group() for m in spans]
    facts = [m for m in spans if _digit(m.group()) is not None]
    if facts and re.search(r'[.!?।॥;:/=]', text[facts[0].start():facts[-1].end()]):
        return None
    if any(t in _CORRECTIONS for t in tokens):
        return None
    if sum(t in _MARKERS for t in tokens) > 1:
        return None
    result = []
    ended = False
    for token in tokens:
        digit = _digit(token)
        if digit is None:
            ended = ended or bool(result)
        elif ended:
            return None
        else:
            result.append(digit)
    return ''.join(result) or None


def adapt_seed(text: str) -> tuple[str, Callable[[str], str]] | None:
    """Adapt one terminal native code payload, restoring context after design.

    Numeral probes stay numerals; English digit-word probes become native words.
    The untouched template restores the exact original spelling and punctuation.
    """
    tokens = _tokens(text)
    markers = [m for m in tokens if m.group() in _MARKERS]
    if len(markers) != 1 or readback_digits(text) is None:
        return None
    native = _HI if re.search(r'[\u0900-\u097f]', text) else (
        _KN if re.search(r'[\u0c80-\u0cff]', text) else None
    )
    if native is None:
        return None
    payload = [m for m in tokens if _digit(m.group()) is not None]
    if not payload or payload[0].start() < markers[0].end():
        return None
    start, end = payload[0].start(), payload[-1].end()
    between = text[markers[0].end():start].strip(' :=')
    if between.casefold() not in {'', 'है', 'हैं', 'is', 'hai', 'ಇದೆ'}:
        return None
    suffix = text[end:]
    if suffix.strip(' \t\r\n.!?।॥') not in {'', 'है', 'hai', 'ಇದೆ'}:
        return None
    digits = readback_digits(text)
    template = 'The code is ' + ' '.join(_EN[int(d)] for d in digits) + '.'
    prefix = text[:start]
    tail = suffix.rstrip().rstrip('.!?।॥')

    def restore(probe: str) -> str:
        if probe == template:
            return text
        match = re.fullmatch(r'The code is (.*?)([.!?।]?)', probe, re.S)
        if match is None:
            raise ValueError('Probe must retain the adapted code context.')
        value = re.sub(r'\b(' + '|'.join(_EN) + r')\b',
                       lambda m: native[int(_WORDS[m.group()])], match[1])
        punctuation = match[2]
        if punctuation == '.' and text.rstrip().endswith('।'):
            punctuation = '।'
        return prefix + value + tail + punctuation

    return template, restore
