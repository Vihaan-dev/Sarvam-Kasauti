"""Deterministic, offline seed designs. No generation or scoring is performed.

Only an explicit code/OTP/PIN followed by a complete digit sequence is inferred.
Unsupported or ambiguous prose receives punctuation edits without invented facts.
Stress seeds intentionally change the fact; expected_digits describes each seed,
not an invariant inherited from its parent. Scripted repeats are never eligible
for timing/pause comparisons. IDs are stable for an identical ordered design.
"""

import hashlib
import re

__all__ = ["design"]

_WORDS = "zero one two three four five six seven eight nine".split()
_DIGITS = {word: str(i) for i, word in enumerate(_WORDS)}
_MARKER = re.compile(r"\b(?:code|otp|pin)\b", re.I)
_PAYLOAD = re.compile(
    r"\b(?:code|otp|pin)\b\s*(?:(?:is|hai)\s*|[:=]\s*)?"
    r"(?P<digits>(?:[0-9]+|zero|one|two|three|four|five|six|seven|eight|nine)"
    r"(?:[\s,\-]+(?:[0-9]+|zero|one|two|three|four|five|six|seven|eight|nine))*)"
    r"(?:\s+hai)?\s*[.!?।]?\s*$",
    re.I,
)


def _fact(text):
    if len(_MARKER.findall(text)) != 1:
        return None
    match = _PAYLOAD.search(text)
    if not match:
        return None
    # Reject other numbers, number words and alternatives in the surrounding prose.
    prefix = text[: match.start()]
    if re.search(r"\d|\b(?:" + "|".join(_WORDS) + r"|or|either|not|nahi|nahin)\b", prefix, re.I):
        return None
    tokens = re.findall(r"[0-9]+|[a-z]+", match["digits"].lower())
    digits = "".join(_DIGITS.get(token, token) for token in tokens)
    return match.span("digits"), digits


def _english(text: str) -> list[dict]:
    """Return the original first, followed by matched, deduplicated seed edits.

    Formatting preserves a recognized fact. Repetition and varied controls change
    it explicitly. Commas/line breaks suppress pause and timing checks because
    those edits can intentionally alter phrasing. No claims about audio are made.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if len(text) > 500:
        raise ValueError("Seed exceeds 500 characters.")
    fact = _fact(text)
    expected = fact[1] if fact else None
    result = []
    seen = set()

    def add(value, edit, intent, digits, checks, parent=None):
        if len(value) > 500 or value in seen:
            return None
        seen.add(value)
        identifier = hashlib.sha256((str(len(result)) + "\0" + value).encode("utf-8")).hexdigest()[
            :20
        ]
        result.append(
            dict(
                id=identifier,
                parent_id=parent,
                text=value,
                edit=edit,
                intent=intent,
                expected_digits=digits,
                eligible_checks=list(checks),
            )
        )
        return identifier

    root = add(text, "original", "control", expected, ["timing", "level", "pause"])
    # Even unmarked prose benefits from a small, fact-preserving edit.
    if text.strip():
        base = text.rstrip()
        punctuation = base[:-1] if base.endswith((".", "!", "?", "।")) else base
        add(punctuation + ".", "terminal period", "preserve", expected, ["level"], root)
        add(punctuation + "?", "terminal question mark", "preserve", expected, [], root)
    if not fact:
        return result
    (start, end), digits = fact

    def replace(
        payload,
        edit,
        intent="preserve",
        value=digits,
        checks=("timing", "level", "pause"),
        parent=root,
    ):
        return add(text[:start] + payload + text[end:], edit, intent, value, checks, parent)

    replace(digits, "compact digits")
    replace(" ".join(digits), "spaced digits")
    replace(" ".join(_WORDS[int(d)] for d in digits), "digit words")
    midpoint = (len(digits) + 1) // 2
    if len(digits) > 1:
        words = [_WORDS[int(d)] for d in digits]
        replace(
            " ".join(words[:midpoint]) + ", " + " ".join(words[midpoint:]),
            "grouped digit words",
            checks=("level",),
        )
        replace(
            " ".join(digits[:midpoint]) + "\n" + " ".join(digits[midpoint:]),
            "line grouped digits",
            checks=("level",),
        )
    # Include a six-digit matched family even for shorter/longer source codes.
    # Repetition lengths increase monotonically; the original is always parent.
    for count in sorted({3, 6, 9, len(digits)}):
        repeated = digits[0] * count
        stress = replace(
            " ".join(_WORDS[int(d)] for d in repeated),
            f"repeated digit words length {count}",
            "stress",
            repeated,
            (),
        )
        replace(
            " ".join(repeated),
            f"repeated spaced digits length {count}",
            "stress",
            repeated,
            (),
            stress or root,
        )
        if count > 1:
            split = (count + 1) // 2
            word = _WORDS[int(digits[0])]
            replace(
                " ".join([word] * split) + ", " + " ".join([word] * (count - split)),
                f"grouped repeated words length {count}",
                "stress",
                repeated,
                (),
                stress or root,
            )
        varied = "".join(str((i + int(digits[0])) % 10) for i in range(count))
        replace(
            " ".join(_WORDS[int(d)] for d in varied),
            f"varied digit control length {count}",
            "control",
            varied,
            (),
            root,
        )
    return result

def design(text: str) -> list[dict]:
    """Compile a typed prompt, restoring its original wrapper and language."""
    from ..languages import adapt_seed
    if not isinstance(text, str) or len(text) > 500:
        return _english(text)
    from .clocks import clock_design
    schedules = clock_design(text)
    if schedules:
        return schedules
    adapted = adapt_seed(text)
    if not adapted:
        return _english(text)
    template, render = adapted
    variants = _english(template)
    seen = set()
    keys = {}
    result = []
    for c in variants:
        script = render(c['text'])
        if script in seen or len(script)>500:
            continue
        seen.add(script)
        identifier = hashlib.sha256(script.encode()).hexdigest()[:20]
        keys[c['id']] = identifier
        result.append(dict(c, text=script, id=identifier,
                           parent_id=keys.get(c["parent_id"])))
    return result or _english(text)
