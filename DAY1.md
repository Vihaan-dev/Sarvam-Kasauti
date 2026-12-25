# Kasauti · Day 1 pilot

I ran 12 direct Bulbul v4 Pro requests and 12 Saaras v3 verbatim transcriptions. Each of six scripts has two fresh takes. The paired scripts and permitted transcript forms live in [the manifest](experiments/pilot.json). One speaker, ishita_enhi_customer_expressive, produced mono PCM16 WAV at 22,050 Hz. I used hi-IN for the train time and en-IN for the other two pairs. The provider returned 12 distinct audio hashes and request IDs. Generation took 0.72–1.13 seconds per request in this run.

## Observations

| Input | Duration in seconds, takes 1 / 2 | Longest internal gap in ms, takes 1 / 2 | Quality warnings |
|---|---|---|---|
| 9:15 in mixed Hindi and English | 3.28 / 3.12 | 160 / 300 | 0 of 2 |
| Time in Hindi words | 2.88 / 3.20 | 60 / 140 | 0 of 2 |
| [SIGH] at start | 3.68 / 3.76 | 480 / 220 | 0 of 2 |
| [SIGH] before four seven two | 3.84 / 4.48 | 260 / 440 | 2 of 2 |
| Neutral announcement | 3.76 / 3.28 | 360 / 260 | 0 of 2 |
| First sentence inside shout tags | 5.30 / 4.66 | 300 / 780 | 0 of 2 |

The most promising follow-up is moving the sigh across a fixed phrase. Both middle placements returned “Some of the audio could not be quality-checked, so it may contain mistakes.” Neither initial placement did. The raw transcripts of these four takes represent the same code in English words, digits or Devanagari. The warning concerns the provider's quality check. The audio still needs listening review. On Day 4, repeat the control and edit, then vary the following phrase and voice independently.

All twelve transcripts contained an allowed rendering of the expected fact. Exact string comparison would have flagged harmless script and number variations. The small authored phrase list checks presence only. Check timing variability on fresh matching controls before applying a threshold. The neutral line varied by 480 ms across unchanged requests. Shouting changes the first sentence intentionally. A whole-file measurement cannot establish carryover into the second sentence.

The analysis uses 20 ms frames and treats frames within 32 dB of the 90th percentile frame level as active. The longest gap excludes the edges. Breath or sound effects can count toward active duration. Soft speech can fall below threshold. These are descriptive measurements with two takes per condition. No speech error has been confirmed. Audio playback was unavailable to this session, so perceptual checks are pending.

## Replay offline

From the original workspace with the ignored local runs/pilot directory present, run the following commands.

```sh
python3.12 -B pilot.py runs/pilot
python3.12 -B -m unittest discover -s tests -v
```

The first command prints JSON. Each take has a WAV, a JSON file with the request body, latency, warnings and request ID, and a .stt.json file with the raw speech recognition response. The existing local report is runs/pilot/results.json. The CLI makes no network requests. Tests use temporary synthetic recordings and run without the pilot directory. The original beta audio stays local pending publication approval.

The TTS input total was 512 characters including tags. The transcription input was 45.24 seconds. The API responses omitted the account balance and billed cost. Public [Sarvam pricing](https://docs.sarvam.ai/api/getting-started/pricing) lists other Bulbul variants. Check the actual beta account usage before scheduling another batch.
