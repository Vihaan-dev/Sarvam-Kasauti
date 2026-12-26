"""Conservative authored English clock seeds and equivalent clock readbacks.

Expectations are HHMM, normalized to 24 hours when a meridiem is explicit.
Bare word clocks use their stated hour (no inferred afternoon). Unsupported
phrases, multiple times, relative times and missing minutes are not inferred.
"""

import hashlib
import re

from kasauti.contracts import Seed

_ONES = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
_TENS = {20: 'twenty', 30: 'thirty', 40: 'forty', 50: 'fifty'}
_PREFIX = re.compile(r'(?P<prefix>(?:(?:the|your) train leaves at|the meeting starts at|the time is)\s+)(?P<clock>.+?)(?P<end>[.!?]?)\s*$', re.I)


def _word(n: int) -> str:
    return _ONES[n] if n < 20 else _TENS[n // 10 * 10] + (' ' + _ONES[n % 10] if n % 10 else '')


def _forms(hour: int, minute: int) -> set[str]:
    h = _word(hour)
    if minute == 0:
        return {h + " o'clock", h + ' zero zero', h + ' oh oh'}
    if minute < 10:
        return {h + ' oh ' + _word(minute), h + ' zero ' + _word(minute)}
    return {h + ' ' + _word(minute)}


def _parse(payload: str) -> tuple[int, int] | None:
    value = payload.strip().lower().replace('-', ' ')
    meridiem = re.search(r'\s*(a\.?\s*m\.?|p\.?\s*m\.?)$', value)
    period = None
    if meridiem:
        period = meridiem[0].strip()[0]
        value = value[:meridiem.start()].strip()
    match = re.fullmatch(r'([0-9]{1,2}):([0-9]{2})', value)
    if match:
        hour, minute = map(int, match.groups())
        if hour > 23 or minute > 59:
            return None
    else:
        # Enumerating complete authored forms avoids guessing boundaries between
        # hour and minute words (e.g. "one two" or "twenty four").
        found = [(h, m) for h in range(24) for m in range(60) if value in _forms(h, m)]
        if len(found) != 1:
            return None
        hour, minute = found[0]
    if period:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if period == 'p' else 0)
    return hour, minute


def read_clock(text: str) -> str | None:
    """Read a complete clock or one of the authored sentence frames.

    Never strip arbitrary prose: negations, alternatives and additional facts
    must remain unsupported rather than silently selecting a time.
    """
    if not isinstance(text, str):
        return None
    value = text.strip().casefold().replace("।",".")
    # Limit normalisation to complete time frames and explicit machine renderings.
    value = re.sub(r"(?<=\d)\.(?=\d\d(?:\s*[ap]\.?m\.?)?[.!?]?$)",":",value)
    if value.startswith("द ट्रेन लीव्स एट "):
        value = "the train leaves at " + value.removeprefix("द ट्रेन लीव्स एट ")
    # Accept Saaras transliterations of English clock words in a Hindi transcript.
    aliases = dict(zip("ज़ीरो वन टू थ्री फोर फाइव सिक्स सेवन एट नाइन टेन इलेवन ट्वेल्व थर्टीन फोर्टीन फिफ्टीन सिक्सटीन सेवेंटीन एटीन नाइनटीन".split(), _ONES))
    aliases.update({"ए":"a", "एम":"m", "पी":"p", "ट्वेंटी":"twenty", "थर्टी":"thirty",
                    "फोर्टी":"forty", "फिफ्टी":"fifty", "ओ":"oh"})
    value = " ".join(aliases.get(token, token) for token in value.rstrip("!?.,").split())
    match = _PREFIX.fullmatch(value)
    payload = match['clock'] if match else value.rstrip('.!?')
    parsed = _parse(payload)
    return f'{parsed[0]:02d}{parsed[1]:02d}' if parsed else None


def clock_design(text: str) -> list[Seed]:
    """Return a deterministic clock family, or [] outside its narrow grammar."""
    if not isinstance(text, str):
        raise TypeError('text must be a string')
    if len(text) > 500:
        return []
    match = _PREFIX.fullmatch(text.strip())
    if not match or (parsed := _parse(match['clock'])) is None:
        return []
    hour, minute = parsed
    prefix = match['prefix']
    rows: list[Seed] = []
    seen: set[str] = set()

    def add(value, edit, intent, h, m, checks, parent=None):
        if value in seen:
            return None
        seen.add(value)
        identifier = hashlib.sha256(('clock\0' + value).encode()).hexdigest()[:20]
        rows.append(Seed(fact_type="time", id=identifier, parent_id=parent, text=value, edit=edit,
                         intent=intent, expected_digits=f'{h:02d}{m:02d}',
                         eligible_checks=list(checks)))
        return identifier

    root = add(text, 'original clock', 'control', hour, minute, ('timing', 'level', 'pause'))

    def renders(h, m, intent, parent):
        suffix = ' AM' if h < 12 else ' PM'
        clock_hour = h % 12 or 12
        for payload, label in [(f'{h:02d}:{m:02d}', '24 hour digits'),
                               (f'{clock_hour}:{m:02d}' + suffix, '12 hour digits'),
                               (sorted(_forms(clock_hour, m))[0] + suffix, 'clock words')]:
            add(prefix + payload + '.', label, intent, h, m, ('timing', 'level', 'pause'), parent)

    renders(hour, minute, 'preserve', root)
    add(prefix + match['clock'] + '?', 'clock question punctuation', 'preserve', hour, minute, (), root)
    # A changed fact is explicitly stress-labelled. Word and digit requests share
    # the changed expectation and have a neutral matched control in this family.
    changed = (minute + 1) % 60
    stress = add(prefix + sorted(_forms(hour % 12 or 12, changed))[0] + (' AM' if hour < 12 else ' PM') + '.',
                 'changed minute stress words', 'stress', hour, changed, (), root)
    add(prefix + f'{hour:02d}:{changed:02d}.', 'changed minute matched control', 'control', hour, changed, (), stress or root)
    return rows
