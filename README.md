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

## Build status

The CLI supports benchmark design, bounded capture, offline analysis and next-request recommendations. Automatic execution of the search loop, fresh confirmation runs and the listening interface are scheduled in the [five-day plan](BUILD_PLAN.md).
