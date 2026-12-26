# Kasauti (कसौटी)

Kasauti is a command-line test harness for **Sarvam Bulbul v4 Pro** built for the Sarvam Year-End Hackathon’s **Beta Testers** track. It takes a sentence, generates variations, and uses recordings and transcripts to recommend what to test next.

## Can you hear six ones?

We asked Bulbul to say *“The code is one one one one one one.”* Across five takes, Sarvam Saaras and local Whisper agreed on six ones once, five ones once and seven ones once. They disagreed on the other two recordings.

That leaves a question for listeners. Did the voice skip a digit, or did both transcribers miscount? Kasauti saves the audio and keeps disputed cases open for blind review.

| Input following “The code is” | Both recovered the expected code | Both agreed on a different code | Recognizers disagreed |
|---|---:|---:|---:|
| one two three four five six | 5/5 | 0/5 | 0/5 |
| one one one one one one | 1/5 | 2/5 | 2/5 |
| 1 1 1 1 1 1 | 3/5 | 0/5 | 2/5 |
| one one one, one one one | 1/5 | 1/5 | 3/5 |

These 20 recordings cover one voice in a follow-up experiment. Three shared mismatches await listening review. The [experiment report](experiments/VOICE_SWEEP.md) explains how we selected the prompts and where the evidence is uncertain.

## Try it offline

From the repository root, run these commands with Python 3.12. The benchmark designer and unit tests use the standard library and work without an API key.

```sh
export PYTHONPATH=src
python3.12 -m kasauti design "Your OTP is 004207."
python3.12 -m unittest discover -s tests
```

Look for `expected_digits` in the JSON. The original keeps both leading zeroes. Formatting edits preserve the value. Stress tests deliberately change it and record the new expected answer. Each case includes its parent, the edit applied, and which audio checks are appropriate.

The current digit parser understands simple English and Roman Hinglish code, OTP and PIN sentences. Other prose gets punctuation variants and acoustic measurements.

## How Kasauti evaluates a take

1. **Generate and save.** The [Bulbul client](src/kasauti/voice/__init__.py) stores each request, WAV, latency, provider warnings and request ID. A run directory keeps its original call budget across restarts.
2. **Measure the recording.** The [audio checks](src/kasauti/evaluation/__init__.py) measure pauses, active duration, level, sustained clipping and abrupt endings. An intentional pause can make a timing comparison ineligible.
3. **Check the spoken facts.** The pilot used **80 Bulbul v4 Pro generations** and **64 Saaras v3 transcriptions**. The [offline scorer](src/kasauti/experiment.py) reads saved Saaras and Whisper transcripts. The [evidence rules](src/kasauti/evidence.py) keep machine discrepancies and blind listener decisions separate. [Pilot notes](DAY1.md) · [Follow-up results](experiments/VOICE_SWEEP.md)
4. **Choose a follow-up.** The [search policy](src/kasauti/search/triage.py) compares edited takes against controls and recommends an exact repeat, a different rendering, or a shorter probe. Replaying the saved code experiment led to a new five-word test.

## Capture a live take

This command spends Sarvam credits. Set `SARVAM_API_KEY` and `PRO_SPEAKER` in your shell environment using a key with Pro access and an enabled speaker ID. Use synthetic codes for testing.

```sh
export PYTHONPATH=src
python3.12 -m kasauti capture runs/example "Your OTP is 004207." \
  --speaker "$PRO_SPEAKER" --language en-IN --budget 3 --count 1 --live
python3.12 -m kasauti replay runs/example
```

Capture generates and measures audio. Replay runs locally and can load saved transcripts. The [Day 2 guide](DAY2.md) covers transcript files, offline replay and blind readbacks. The original beta recordings and credentials remain private, so the full archive command requires the local experiment files.

## Run the automatic search and listening studio

From the repo root, use Python 3.12. These commands use the private recordings on the pilot machine. The server binds to loopback. Listening, script design and replay spend zero credits.

```sh
export PYTHONPATH=src
python3.12 -m kasauti search --budget 20 > runs/replay-20.json
python3.12 -m kasauti studio --port 8766
```

Open [Hinglish](http://127.0.0.1:8766/#mix) and count the zeros on B before revealing its readbacks. Compare takes 4, 6 and 8. The original 20 tab supports budgeted, cancellable archive replay. The other tabs play saved API runs. Private experiment files are excluded from Git. On a clean checkout, use the offline design command and tests above, or create a recording directory using the opt-in live command below. The studio discovers completed experiment folders beneath its recordings directory at startup.

### Metered CLI

Use an enabled speaker and export SARVAM_API_KEY on the server. The optional local Whisper base decoder needs cached weights at ~/.cache/whisper/base.pt, ffmpeg, torch and openai-whisper installed in the decoder interpreter. Set KASAUTI_WHISPER_PYTHON to that interpreter path. Run a new experiment under a fresh folder using synthetic codes.

```sh
export PYTHONPATH=src
python3.12 -m kasauti search --live --directory runs/day3/trial \
  --text "Your code is 824396." --language en-IN --speaker "$PRO_SPEAKER" \
  --budget 12 --decisions 3 > runs/trial-report.json
```

Each TTS and Saaras call has its own attempt reservation. The generation limit also caps Saaras. The Decisions cap is separate. Create a STOP file inside the experiment directory to prevent further dispatch. A fresh experiment directory prevents reuse of a paid run. The CLI retains original WAVs, request metadata, warning flags, transcripts, per-step decisions and a JSON report. Interrupted attempts stay reserved. Use --preserve-only for formatting edits that retain the fact.

### Day 3 observations

After the 20-clip archive test we ran 64 fresh Bulbul v4 Pro requests, 64 Saaras v3 reads and 19 [Sarvam Prism Decisions](src/kasauti/decisions.py) requests. English and Hindi code prompts, Kannada, mixed Hindi/English and English train times were covered. The [adaptive loop](src/kasauti/search/loop.py) explores, repeats suspicious edits against varied controls, and attempts shorter repeated runs after fresh reproduction. The [live runner](src/kasauti/runner.py) gives Prism just the two machine transcripts. It helps prioritise listening without changing the authored expectation or counting as another listener.

The Hinglish stress case expected six zeroes. Two readbacks agreed on five in discovery and one of two edited replays. The other replay had conflicting reads. This lead remains unconfirmed. Kannada showed eight single-reader results out of twelve. The six clock readbacks initially failed parsing. We added support for dotted times and transliterated readbacks after inspecting those clips, so these six are parser regression examples. No new synthesis defect has been verified by listeners.

Run the full suite with `PYTHONPATH=src python3.12 -m pytest -q` with pytest installed. See [the build plan](BUILD_PLAN.md) for later milestones.
