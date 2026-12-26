import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
import urllib.error

from kasauti.voice import recognition as r


class RecognitionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.wav = Path(self.directory.name) / 'private-name.wav'
        self.wav.write_bytes(b'RIFF-test-audio')
        self.env = patch.dict(os.environ, {'SARVAM_API_KEY': 'private-secret'})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_saaras_request_and_verbatim_result(self):
        result = {'transcript': '  ०० seven! ', 'request_id': 'r1', 'extra': [1]}
        def transport(request):
            self.assertEqual(request.full_url, 'https://api.sarvam.ai/speech-to-text')
            self.assertEqual(request.get_method(), 'POST')
            self.assertEqual(request.get_header('Api-subscription-key'), 'private-secret')
            for value in (b'saaras:v3', b'verbatim', b'en-IN', b'RIFF-test-audio'):
                self.assertIn(value, request.data)
            self.assertIn(b'filename="take.wav"', request.data)
            self.assertNotIn(b'private-name', request.data)
            return result
        self.assertIs(r.transcribe(self.wav, 'en-IN', transport=transport), result)

    def test_missing_key_never_calls_transport(self):
        with patch.dict(os.environ, {}, clear=True):
            transport = Mock()
            with self.assertRaises(r.RecognitionError):
                r.transcribe(self.wav, 'en-IN', transport=transport)
            transport.assert_not_called()

    def test_safe_failures(self):
        for error in (urllib.error.HTTPError('secret', 429, 'private-secret', {}, None),
                      RuntimeError('private-secret')):
            with self.subTest(error=type(error)), self.assertRaises(r.RecognitionError) as caught:
                r.transcribe(self.wav, 'en-IN', transport=Mock(side_effect=error))
            self.assertNotIn('private-secret', str(caught.exception))
        self.assertEqual(caught.exception.http_status, None)
        with self.assertRaises(r.RecognitionError) as caught:
            r.transcribe(self.wav, 'en-IN', transport=Mock(side_effect=
                urllib.error.HTTPError('secret', 422, 'secret', {}, None)))
        self.assertEqual(caught.exception.http_status, 422)

    def test_invalid_provider_result(self):
        for result in ({}, {'transcript': 'text'}, {'request_id': 'r', 'transcript': None}):
            with self.assertRaises(r.RecognitionError):
                r.transcribe(self.wav, 'en-IN', transport=lambda _: result)

    def test_default_transport_is_mocked(self):
        response = io.StringIO(json.dumps({'transcript': 'text', 'request_id': 'r'}))
        with patch.object(r.urllib.request, 'urlopen', return_value=response) as opened:
            self.assertEqual(r.transcribe(self.wav, 'hi-IN')['transcript'], 'text')
            self.assertEqual(opened.call_args.kwargs, {'timeout': 95})

    def test_whisper_reuses_system_python_process(self):
        process = Mock()
        process.poll.return_value = None
        process.stdin = io.StringIO()
        process.stdout = io.StringIO('{"text":"first"}\n{"text":"second"}\n')
        with patch.object(r, '_process', None), patch.object(r.subprocess, 'Popen', return_value=process) as launch:
            self.assertEqual(r.whisper_local(self.wav, 'hi-IN'), 'first')
            self.assertEqual(r.whisper_local(self.wav, 'en-IN'), 'second')
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0][:2], ['/usr/bin/python3', '-u'])
            requests = [json.loads(line) for line in process.stdin.getvalue().splitlines()]
            self.assertEqual([item['language'] for item in requests], ['hi', 'en'])
            self.assertIn("whisper.load_model(str(weights)", r._DECODER)
            self.assertIn('if not weights.is_file()', r._DECODER)

    def test_decoder_failure_is_safe_and_closed(self):
        process = Mock()
        process.poll.return_value = None
        process.stdin = io.StringIO()
        process.stdout = io.StringIO('{"error":"private-secret"}\n')
        with patch.object(r, '_process', process):
            with self.assertRaises(r.RecognitionError) as caught:
                r.whisper_local(self.wav, 'en')
            self.assertNotIn('private-secret', str(caught.exception))
            process.terminate.assert_called_once()
            self.assertIsNone(r._process)


if __name__ == '__main__':
    unittest.main()
