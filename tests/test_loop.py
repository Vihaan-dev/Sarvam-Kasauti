"""Offline injected recordings exercise the adaptive policy without providers."""

from kasauti.evidence import assess
from kasauti.search import design
from kasauti.search.loop import run_search


def recorder(trigger=lambda c, n: False):
    calls = []

    def ask(case, phase, reason):
        calls.append((case, phase, reason))
        identifier = str(len(calls))
        expected = case['expected_digits']
        spoken = expected[:-1] if expected and trigger(case, len(calls)) else expected
        return dict(id=identifier, case_id=case['id'], status='ok',
                    measurements=dict(pcm_sha256=identifier, active_ms=1000,
                                      pause_ms=0, pause_start_ms=None, level_dbfs=-18),
                    evidence=assess(expected, {'a': spoken or '', 'b': spoken or ''}))
    return calls, ask


def threshold(case, _):
    digits = case['expected_digits'] or ''
    return (len(digits) >= 4 and len(set(digits)) == 1
            and ' '.join(['eight'] * len(digits)) in case['text'])


def test_hidden_threshold_shrinks_six_to_four_within_24_calls():
    calls, ask = recorder(threshold)
    result = run_search('Your verification code is 824396.', ask, budget=24)
    reproduced = [f for f in result['findings'] if f['status'] == 'reproduced_lead']
    by_id = {c['id']: c for c in result['cases']}
    assert [len(by_id[f['smallest_case_id']]['expected_digits']) for f in reproduced][:3] == [6, 5, 4]
    assert len(calls) <= 24
    for finding in reproduced:
        assert finding['hit_counts']['confirmation'] == 2
        assert finding['hit_counts']['control'] == 0
        assert not set(finding['discovery_edited_take_ids']) & set(finding['confirmation_edited_take_ids'])
    assert [phase for _, phase, _ in calls[4:8]] == ['confirmation'] * 4
    assert [c['intent'] for c, _, _ in calls[4:8]] == ['control', 'stress', 'control', 'stress']


def test_saved_inventory_seeks_every_available_script_without_confirmation_claims():
    cases = design('Your verification code is 8243.')
    available = {c['text']: 1 for c in cases[:20]}
    calls, ask = recorder(threshold)
    result = run_search(cases[0]['text'], ask, budget=20, available=available)
    assert len(calls) == 20
    assert {c['text'] for c, _, _ in calls} == set(available)
    assert all(f['status'] == 'unconfirmed_lead' for f in result['findings'])
    assert all(not f['confirmation_edited_take_ids'] for f in result['findings'])
    assert all(c['text'] in available for c, _, _ in calls)


def test_cancellation_and_runtime_error_bound_invocations():
    calls, ask = recorder()
    result = run_search('Code is 824396.', ask, budget=24, stopped=lambda: len(calls) >= 2)
    assert len(calls) == 2
    assert result['stop_reason'] == 'cancelled'
    failures = []

    def fail(*args):
        failures.append(args)
        raise RuntimeError('caller budget exhausted')
    result = run_search('Code is 824396.', fail, budget=10)
    assert len(failures) == 1
    assert result['stop_reason'] == 'ask_stopped'
    assert result['next_probe']['phase'] == 'baseline'


def test_no_fault_and_isolated_error_do_not_reproduce():
    for trigger in (lambda c, n: False, lambda c, n: n == 4):
        calls, ask = recorder(trigger)
        result = run_search('Code is 824396.', ask, budget=24)
        assert len(calls) <= 24
        assert not any(f['status'] == 'reproduced_lead' for f in result['findings'])


def test_duplicate_pcm_and_listener_suppression():
    for suppress in (False, True):
        calls, base = recorder(threshold)

        def ask(*args):
            take = base(*args)
            if suppress:
                take['evidence']['review'] = 'recognition_error_likely'
            else:
                take['measurements']['pcm_sha256'] = 'same-recording'
            return take
        result = run_search('Code is 824396.', ask, budget=16)
        assert len(calls) == 16
        assert not any(f['status'] == 'reproduced_lead' for f in result['findings'])


def test_preserve_only_and_zero_budget():
    calls, ask = recorder()
    result = run_search('Code is 824396.', ask, budget=16, preserve_only=True)
    assert all(c['intent'] != 'stress' for c in result['cases'])
    assert all(c['intent'] != 'stress' for c, _, _ in calls)
    calls, ask = recorder()
    assert run_search('Code is 824396.', ask, budget=0)['stop_reason'] == 'budget_exhausted'
    assert not calls


def test_eligible_acoustic_lead_uses_fresh_replays():
    calls, base = recorder()

    def ask(case, *args):
        take = base(case, *args)
        if case['edit'] == 'spaced digits':
            take['measurements']['pause_ms'] = 1200
        return take
    result = run_search('Code is 824396.', ask, budget=24, preserve_only=True)
    assert any(f['signal'] == 'pause' and f['status'] == 'reproduced_lead'
               for f in result['findings'])
