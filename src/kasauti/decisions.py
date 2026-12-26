"""Ask Prism for a second opinion on readback equivalence without sending the answer."""
import json
import os
import urllib.request


def compare_reads(lines, *, transport=None):
    observations = [lines.get(name, "").strip() for name in ("saaras", "whisper")]
    if not all(observations):
        raise ValueError("Two non-empty readbacks are required")
    body = {
        "model": "sarvam-prism",
        "state": json.dumps({"A": observations[0], "B": observations[1]}, ensure_ascii=False),
        "questions": {
            "readback": {
                "type": "choice",
                "instructions": (
                    "Compare the code spoken in the two transcripts. Ignore the introductory "
                    "phrase, script and punctuation. Count each digit, including repetitions "
                    "and leading zeros. Hindi, Kannada and English spellings can be equivalent."
                ),
                "criteria": {
                    "same": "Both unambiguously read the same ordered sequence of digits.",
                    "different": "They clearly differ in digit count, order or value.",
                    "unclear": "Either code is ambiguous or missing, or has a correction.",
                },
            }
        },
    }
    if transport is None:
        request = urllib.request.Request(
            "https://api.sarvam.ai/v2/systemone",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     "api-subscription-key": os.environ["SARVAM_API_KEY"]},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
    else:
        result = transport(body)
    answer = result["answers"]["readback"]
    if answer["choice"] not in body["questions"]["readback"]["criteria"]:
        raise ValueError("Unexpected decision label")
    return dict(model=body["model"], choice=answer["choice"],
                confidence=answer.get("confidence"), probabilities=answer.get("probabilities"),
                request_id=result.get("request_id"))
