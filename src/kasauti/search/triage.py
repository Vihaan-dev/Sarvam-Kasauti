"""One-step, offline decisions. Callers choose which measurements are visible."""

from collections import defaultdict

from ..contracts import Seed, Take
from ..evidence import compare


def next_probe(cases: list[Seed], takes: list[Take]) -> dict:
    """Recommend the next input from revealed observations, without consuming credits."""
    groups = defaultdict(dict)
    attempted = set()
    for take in takes:
        case_id = take["case_id"]
        attempted.add(case_id)
        if take["status"] == "ok":
            groups[case_id].setdefault(take["measurements"]["pcm_sha256"], take)
    root = cases[0]

    def proposal(case, reason, **details):
        return dict(case=case, reason=reason, **details)

    if len(groups[root["id"]]) < 3:
        return proposal(root, "establish_repeat_variation")

    # Compare rates of a readback discrepancy against digit-diverse controls.
    # Keep recognition disagreement as a separate review task.
    leads = []
    for case in cases:
        if case["intent"] == "control" or not groups.get(case["id"]):
            continue
        rows = list(groups[case["id"]].values())
        peers = [
            c
            for c in cases
            if c["intent"] == "control"
            and len(c["expected_digits"] or "") == len(case["expected_digits"] or "")
        ]
        if not peers:
            continue
        baseline = list(groups[peers[0]["id"]].values())
        if not baseline:
            return proposal(peers[0], "missing_matched_control")

        def mismatch_count(observations):
            return sum(
                row["evidence"]["status"] == "shared_mismatch"
                and row["evidence"]["review"] in {"pending", "listener_mismatch"}
                for row in observations
            )

        hits = mismatch_count(rows)
        rate_delta = hits / len(rows) - mismatch_count(baseline) / len(baseline)
        # An intentional change in code length makes whole-clip timing incomparable.
        acoustic = compare(baseline, rows, case["eligible_checks"])
        largest = max((v["score"] for v in acoustic), default=0)
        if (rate_delta > 0 and (hits >= 2 or len(rows) < 3)) or largest >= 3:
            leads.append((max(3 * rate_delta, largest), case, rows, peers[0], hits))
    if leads:
        score, case, rows, control, hits = max(leads, key=lambda lead: lead[0])
        evidence = dict(
            based_on=case["id"],
            hits=hits,
            observations=len(rows),
            control=control["id"],
            priority=round(score, 3),
        )
        if len(groups[control["id"]]) < 3:
            return proposal(control, "collect_matched_controls", **evidence)
        if len(rows) < 3:
            return proposal(case, "repeat_same_request", **evidence)
        for child in cases:
            if (
                child["parent_id"] == case["id"]
                and child["expected_digits"] == case["expected_digits"]
                and child["id"] not in attempted
            ):
                return proposal(child, "change_rendering_keep_fact", **evidence)
        # Probe the adjacent shorter length. Recheck its control separately.
        digits = case["expected_digits"]
        if digits and len(set(digits)) == 1 and len(digits) > 2 and digits[0].isascii():
            from . import design

            word = "zero one two three four five six seven eight nine".split()[int(digits[0])]
            marker = " ".join([word] * len(digits))
            if marker in case["text"]:
                shorter = case["text"].replace(marker, " ".join([word] * (len(digits) - 1)), 1)
                if all(row["text"] != shorter for row in cases):
                    child = design(shorter)[0]
                    if child["expected_digits"] == digits[:-1]:
                        child.update(
                            parent_id=case["id"],
                            intent="stress",
                            edit="reduce repetition by one",
                            eligible_checks=[],
                        )
                        return proposal(child, "probe_shorter_run", **evidence)
    # Cover the seed length before trying shorter and longer variants.
    remaining = [c for c in cases if c["id"] not in attempted]
    if not remaining:
        return dict(case=None, reason="pool_exhausted")
    width = len(root["expected_digits"] or "")

    def order(c):
        return (
            abs(len(c["expected_digits"] or "") - width),
            c["intent"] != "stress",
            c["parent_id"] != root["id"],
        )

    return proposal(min(remaining, key=order), "explore_untried_edit")
