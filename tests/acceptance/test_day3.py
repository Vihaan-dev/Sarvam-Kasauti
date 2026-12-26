"""Independent Day 3 safety acceptance. All transports fail closed offline."""
import base64
import io
import json
import math
from pathlib import Path
import struct
import tempfile
import unittest
import urllib.error
import wave
from unittest.mock import patch

from kasauti.contracts import Voice
from kasauti.runner import Ledger, live_search, saved_search


def audio_response(index=1):
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as wav:
        wav.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
        wav.writeframes(b''.join(struct.pack('<h', round(8000 * math.sin(
            2 * math.pi * (230 + index) * i / 8000))) for i in range(4800)))
    return dict(request_id=f'offline-{index}', audios=[base64.b64encode(stream.getvalue()).decode()])


class Day3Acceptance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.count = 0
        # Guard every urllib-backed provider path, including Prism and STT.
        guard = patch('urllib.request.urlopen', side_effect=AssertionError('Network forbidden'))
        guard.start()
        self.addCleanup(guard.stop)

    def tts(self, body):
        self.count += 1
        return audio_response(self.count)

    def run_live(self, name='run', **overrides):
        options = dict(budget=6, tts=self.tts,
                       stt=lambda *args: dict(transcript='123456'),
                       local=lambda *args: '123456')
        options.update(overrides)
        return live_search(self.root / name, Voice('offline', 'en-IN'),
                           'The code is one two three four five six.', **options)

    def slots(self, name='run', kind='tts'):
        return [json.loads(p.read_text()) for p in sorted(
            (self.root / name / 'attempts').glob(f'{kind}-*.json'))]

    def test_abort_during_synthesis_retains_audio_and_prevents_readbacks(self):
        cancelled = False
        def synth(body):
            nonlocal cancelled
            cancelled = True
            return self.tts(body)
        result = self.run_live(tts=synth, stopped=lambda: cancelled,
                               stt=lambda *a: self.fail('STT after stop'),
                               local=lambda *a: self.fail('Local readback after stop'))
        self.assertEqual(result['calls'], dict(tts=1, stt=0, decisions=0))
        self.assertEqual(result['status'], 'stopped')
        self.assertTrue((self.root / 'run/take-001/audio.wav').exists())
        self.assertEqual(self.slots()[0]['status'], 'ok')

    def test_stt_failure_is_charged_and_stops_future_synthesis(self):
        def fail(*args):
            raise RuntimeError('offline STT failure')
        result = self.run_live(stt=fail)
        self.assertEqual(result['calls'], dict(tts=1, stt=1, decisions=0))
        self.assertEqual(result['stop_reason'], 'readback_failed')
        self.assertEqual(result['takes'][0]['status'], 'readback_failed')
        self.assertEqual(result['findings'], [])
        self.assertEqual(self.slots(kind='stt')[0]['status'], 'failed')

    def test_tts_throttle_consumes_one_slot_without_retry_storm(self):
        def throttle(body):
            self.count += 1
            raise urllib.error.HTTPError('https://offline.invalid', 429, 'throttle',
                                         {'Retry-After': '60'}, None)
        result = self.run_live(tts=throttle)
        self.assertEqual(self.count, 1)
        self.assertEqual(result['calls']['tts'], 1)
        self.assertEqual(result['calls']['stt'], 0)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['findings'], [])
        self.assertEqual(self.slots()[0]['error']['http_status'], 429)

    def test_stt_throttle_is_separately_charged(self):
        def throttle(*args):
            raise urllib.error.HTTPError('https://offline.invalid', 429, 'throttle', {}, None)
        result = self.run_live(stt=throttle)
        self.assertEqual(result['calls'], dict(tts=1, stt=1, decisions=0))
        self.assertEqual(self.slots(kind='stt')[0]['http_status'], 429)

    def test_interrupted_reservation_cannot_be_reused_after_restart(self):
        ledger = Ledger(self.root, {'tts': 2}, lambda: False)
        def interrupt():
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            ledger.call('tts', 'first', interrupt)
        reserved = (self.root / 'attempts/tts-001.json').read_bytes()
        restarted = Ledger(self.root, {'tts': 2}, lambda: False)
        restarted.call('tts', 'second', lambda: {'status': 'ok'})
        self.assertEqual((self.root / 'attempts/tts-001.json').read_bytes(), reserved)
        self.assertEqual(restarted.counts()['tts'], 2)
        with self.assertRaisesRegex(RuntimeError, 'budget exhausted'):
            restarted.call('tts', 'third', lambda: self.fail('Reused reservation'))

    def test_duplicate_run_directory_cannot_spend_or_overwrite(self):
        self.run_live(budget=1)
        before = (self.root / 'run/result.json').read_bytes()
        with self.assertRaises(FileExistsError):
            self.run_live(budget=1, tts=lambda b: self.fail('Duplicate run spent'))
        self.assertEqual((self.root / 'run/result.json').read_bytes(), before)

    def test_budget_stop_counts_every_attempt(self):
        result = self.run_live(budget=2)
        self.assertEqual(self.count, 2)
        self.assertEqual(result['calls'], dict(tts=2, stt=2, decisions=0))
        self.assertEqual(result['stop_reason'], 'budget_exhausted')
        self.assertEqual(len(result['takes']), 2)

    def test_prism_opinion_cannot_change_evidence_or_search(self):
        bodies = []
        def prism(choice):
            def respond(body):
                bodies.append(body)
                return {'answers': {'readback': {'choice': choice}}}
            return respond
        common = dict(budget=4, prism_cap=4, local=lambda *a: '999999',
                      stt=lambda *a: {'transcript': '999999'})
        first = self.run_live('same', decisions=prism('same'), **common)
        self.count = 0
        second = self.run_live('different', decisions=prism('different'), **common)
        self.assertEqual(first['decisions'], second['decisions'])
        self.assertEqual(first['findings'], second['findings'])
        self.assertEqual([t['evidence'] for t in first['takes']],
                         [t['evidence'] for t in second['takes']])
        self.assertTrue(bodies)
        self.assertTrue(all(set(json.loads(b['state'])) == {'A', 'B'} for b in bodies))
        self.assertEqual(first['calls']['decisions'], 4)

    def test_preserve_only_never_schedules_stress_or_changes_fact(self):
        result = self.run_live(budget=10, preserve_only=True)
        self.assertTrue(result['decisions'])
        for decision in result['decisions']:
            self.assertNotEqual(decision['case']['intent'], 'stress')
            self.assertEqual(decision['case']['expected_digits'], '123456')
        self.assertTrue(all(c['intent'] != 'stress' for c in result['cases']))

    def test_saved_clips_are_exact_matched_and_never_fresh_confirmations(self):
        if not Path('runs/sweep').is_dir():
            self.skipTest('Private saved clips unavailable')
        observed = []
        result = saved_search(budget=20, on_take=lambda c, t, p, r: observed.append((c, t)))
        self.assertEqual(result['source'], 'saved')
        self.assertEqual(result['calls'], {})
        self.assertEqual(result['attempts'], 20)
        self.assertEqual(len({t['id'] for _, t in observed}), 20)
        for case, take in observed:
            self.assertEqual(case['id'], take['case_id'])
        self.assertTrue(all(f['status'] != 'reproduced_lead' for f in result['findings']))
        self.assertTrue(all(not f['confirmation_edited_take_ids'] for f in result['findings']))


if __name__ == '__main__':
    unittest.main()
