"""Bounded synchronous search; the caller owns billing and recording storage."""

from collections import Counter

from ..contracts import Seed, Take
from ..evidence import compare
from . import _WORDS, _fact, design


def run_search(seed: str, ask, *, budget: int, stopped=lambda: False,
               available=None, preserve_only=False) -> dict:
    """Discover leads and replay both conditions before reducing a repeated run.

    ``available`` is a finite saved-clip inventory, never fresh confirmation.
    Every invocation (including one raising RuntimeError) consumes a slot here;
    the parent remains responsible for the authoritative attempt ledger.
    """
    if type(budget) is not int or budget < 0:
        raise ValueError("budget must be a nonnegative integer")
    cases: list[Seed] = [c for c in design(seed)
                         if not preserve_only or c['intent'] != 'stress']
    if preserve_only:
        original_fact = cases[0]['expected_digits']
        cases = [case for case in cases if case['expected_digits'] == original_fact]
    takes: list[Take] = []
    decisions = []
    findings = []
    used = Counter()
    calls = 0
    stop_reason = 'pool_exhausted'
    pending = dict(case=None, phase='explore', reason='pool_exhausted')
    halted = False

    def can(case):
        return available is None or used[case['text']] < available.get(case['text'], 0)

    def request(case, phase, reason):
        nonlocal calls, pending, stop_reason, halted
        pending = dict(case=case, phase=phase, reason=reason)
        if stopped():
            stop_reason, halted = 'cancelled', True
            return None
        if calls >= budget:
            stop_reason, halted = 'budget_exhausted', True
            return None
        if not can(case):
            return None
        decisions.append(dict(pending))
        calls += 1
        used[case['text']] += 1
        try:
            take = ask(case, phase, reason)
        except RuntimeError:
            stop_reason = 'cancelled' if stopped() else 'ask_stopped'
            halted = True
            return None
        takes.append(take)
        return take

    def rows(case):
        unique = {}
        for take in takes:
            if take['case_id'] == case['id'] and take['status'] == 'ok':
                digest = take['measurements'].get('pcm_sha256')
                if digest:
                    unique.setdefault(digest, take)
        return list(unique.values())

    def hits(observations):
        return sum(t.get('evidence', {}).get('status') == 'shared_mismatch'
                   and t['evidence'].get('review') in {'pending', 'listener_mismatch'}
                   for t in observations)

    def signal(control, case, control_rows=None, edit_rows=None):
        baseline = rows(control) if control_rows is None else control_rows
        edits = rows(case) if edit_rows is None else edit_rows
        if not baseline or not edits:
            return 0, 'none', []
        acoustics = compare(baseline, edits, case['eligible_checks'])
        strongest = max(acoustics, key=lambda f: f['score'], default=None)
        gap = hits(edits) / len(edits) - hits(baseline) / len(baseline)
        if strongest and strongest['score'] >= 3:
            return strongest['score'], strongest['signal'], acoustics
        if gap > 0:
            return 3 * gap, 'shared_mismatch', acoustics
        return 0, 'none', acoustics

    def register(case):
        existing = next((c for c in cases if c['text'] == case['text']), None)
        if existing:
            return existing
        cases.append(case)
        return case

    def matched(case):
        width = len(case['expected_digits'] or '')
        peers = [c for c in cases if c['intent'] == 'control'
                 and len(c['expected_digits'] or '') == width]
        # Prefer a varied code, rather than using repeated words as their own control.
        if case.get("fact_type") == "time":
            peers = [c for c in peers if c["expected_digits"] == case["expected_digits"]]
        peers.sort(key=lambda c: len(set(c['expected_digits'] or '')) <= 1)
        return peers[0] if peers else None

    def shorter(case):
        # Re-render in the same script and preserve a distinct comparison of equal length.
        from ..languages import adapt_seed
        digits = case['expected_digits']
        if preserve_only or case.get("fact_type") or not digits or len(digits) <= 2 or len(set(digits)) != 1:
            return None
        adapted = adapt_seed(case["text"])
        template, render = adapted or (case["text"], str)
        fact = _fact(template)
        if not fact:
            return None
        (start,end), _ = fact
        word = _WORDS[int(digits[0])]
        if template[start:end] != " ".join([word]*len(digits)):
            return None
        width = len(digits)-1
        def make(words):
            return design(render(template[:start] + " ".join(words) + template[end:]))[0]
        child = make([word]*width)
        control = make([_WORDS[(int(digits[0])+i)%10] for i in range(width)])
        if child["expected_digits"] != digits[:-1] or not control["expected_digits"]:
            return None
        child.update(parent_id=case["id"], edit="reduce repetition by one",
                     intent="stress", eligible_checks=[])
        child = register(child)
        control.update(parent_id=child["id"], edit="shorter varied matched control", eligible_checks=[])
        register(control)
        return child

    root = cases[0]
    while len(rows(root)) < 3 and can(root) and not halted:
        request(root, 'baseline', 'establish_three_distinct_controls')

    # Same-length repeated words are a useful stress probe, independent of digit.
    # Other families retain deterministic coverage when no lead survives replay.
    width = len(root['expected_digits'] or '')
    pool = sorted(cases[1:], key=lambda c: (
        abs(len(c['expected_digits'] or '') - width),
        not c['edit'].startswith('repeated digit words'),
        c['intent'] == 'control'))
    explored = set()
    # Each lead owns its own successful reductions. An unrelated finding
    # must never inherit the smallest reproducer from a different family.
    lineage = {}
    while pool and not halted:
        case = pool.pop(0)
        if case['text'] in explored or not can(case):
            continue
        explored.add(case['text'])
        control = matched(case)
        if case['intent'] == 'control':
            if rows(case):
                continue
            request(case, 'explore', 'cover_untried_control')
            continue
        if control is None:
            continue
        while len(rows(control)) < 3 and can(control) and not halted:
            request(control, "baseline", "collect_length_matched_variation")
        if len(rows(control)) < 3:
            continue
        if halted:
            break
        ancestor = lineage.get(case["id"])
        take = request(case, "discovery", "probe_shorter_run" if ancestor else "explore_untried_edit")
        if halted:
            break
        # A first clean read can mask output variation. Rotate through the same
        # edit families, giving a new draw a chance to change the search.
        if available is not None:
            while can(case) and not halted:
                request(case, "discovery", "inspect_saved_repetition")
        elif not halted and not rows(case):
            continue
        score, kind, acoustic = signal(control, case)
        if not take or not score:
            continue
        discovery_controls = rows(control)
        discovery_edits = rows(case)
        # All these requests occur after discovery and alternate both sides.
        before_ids = {t['id'] for t in takes}
        for _ in range(2 if available is None else 0):
            request(control, 'confirmation', 'fresh_matched_control_replay')
            if halted:
                break
            request(case, 'confirmation', 'fresh_edited_replay')
            if halted:
                break
        fresh_c = [t for t in rows(control) if t['id'] not in before_ids]
        fresh_e = [t for t in rows(case) if t['id'] not in before_ids]
        replay_score, replay_kind, _ = signal(control, case, fresh_c, fresh_e)
        if kind == 'shared_mismatch':
            reproduced = hits(fresh_e) >= 2 and replay_kind == kind and replay_score > 0
        else:
            # Both new edited recordings must independently show the acoustic shift.
            reproduced = all(
                any(f["signal"] == kind and f["score"] >= 3
                    for f in compare(fresh_c, [t], case["eligible_checks"]))
                for t in fresh_e
            )
        reproduced = (reproduced and len(fresh_c) >= 2 and len(fresh_e) >= 2
                      and len(rows(control)) >= 3 and len(rows(case)) >= 3
                      and available is None)
        original = ancestor[0] if ancestor else case["id"]
        smallest = case["id"] if reproduced else (ancestor[1] if ancestor else None)
        finding = dict(
            signal=kind, status='reproduced_lead' if reproduced else 'unconfirmed_lead',
            reason='fresh_interleaved_replay' if reproduced else 'requires_fresh_replay_and_listening',
            original_case_id=original or case['id'], smallest_case_id=smallest,
            control_take_ids=[t['id'] for t in rows(control)],
            edited_take_ids=[t['id'] for t in rows(case)],
            discovery_control_take_ids=[t['id'] for t in discovery_controls],
            discovery_edited_take_ids=[t['id'] for t in discovery_edits],
            confirmation_control_take_ids=[t['id'] for t in fresh_c],
            confirmation_edited_take_ids=[t['id'] for t in fresh_e],
            hit_counts=dict(discovery=hits(discovery_edits), discovery_n=len(discovery_edits),
                            confirmation=hits(fresh_e), confirmation_n=len(fresh_e),
                            control=hits(fresh_c), control_n=len(fresh_c)),
            raw_values=dict(acoustic=acoustic), score=score, regions_ms={},
        )
        findings.append(finding)
        if reproduced and not halted:
            child = shorter(case)
            if child and child['text'] not in explored:
                lineage[child["id"]] = (original, smallest)
                pool.insert(0, child)
    if available is not None:
        for known in cases:
            while can(known) and not halted:
                request(known, "baseline" if known["intent"] == "control" else "discovery",
                        "inspect_remaining_saved_take")
    if not halted:
        if stopped():
            stop_reason = 'cancelled'
        elif calls >= budget:
            stop_reason = 'budget_exhausted'
        elif available is not None:
            stop_reason = 'available_exhausted'
        pending = dict(case=None, phase='complete', reason=stop_reason)
    return dict(cases=cases, takes=takes, decisions=decisions, findings=findings,
                stop_reason=stop_reason, next_probe=pending)
