# Kasauti · Day 2

The first benchmark starts with **The code is one two three four five six.** The program derives its own digit expectation, proposes alternative scripts and recommends a follow-up using the evidence available at each step. The [build plan](BUILD_PLAN.md) describes the search policy. Day 2 stops at a proposed request. Day 3 connects those decisions to automatic execution and fresh confirmation.

## Run locally

Use Python 3.12 from the repository root. The offline CLI and unit suite use the standard library.

```sh
export PYTHONPATH=src
python3.12 -m kasauti design "Your OTP is 004207."
python3.12 -m unittest discover -s tests
python3.12 -m kasauti archive > runs/day2.json
```

Design and tests work on a clean checkout. Archive requires the private Day 1 recordings and metadata under `runs/sweep/`. The [paired manifest](fixtures/pair.json) pins the request texts, selected settings, take names and WAV hashes. Each saved request must exactly match its generated case and have a distinct provider ID. An alternative seed can match only a subset of saved cases. The benchmark generator never reads this manifest.

### What actually happened on replay

The code sentence yielded 17 unique scripts. Four matched the saved experiment, with five takes per script. The counts below are machine readbacks. These data informed the design and are unsuitable for an independent validation claim.

| Input form | Both read expected | Both read the same unexpected value | Different reads |
|---|---:|---:|---:|
| Varied digits in words | 5 | 0 | 0 |
| Six identical digit words | 1 | 2 | 2 |
| Same six spaced numerals | 3 | 0 | 2 |
| Same six words with a comma | 1 | 1 | 3 |

Three takes warrant blind listening — hold1_3, hold1_4 and hold2_4. All 20 requests returned without quality warnings. The original paired selection was manual. The offline decision trace reveals rows in manifest order, one at a time. It does not simulate a newly executed experiment or use the recognizers to choose which recordings enter the set.

The replay starts by requesting three baseline takes. After seeing the repeated-word discrepancies, it proposes changing how the six digits are written. Once those alternatives have been observed it suggests **The code is one one one one one.** This new five-word probe expects 11111. That is a test of how short a run can still cause the discrepancy. It needs a fresh five-digit control and fresh repeats before any conclusion.

### How to decide whether speech is wrong

Saaras and Whisper read the **same** recording. Preserve both readings. If they differ, the recognizers disagree. A shared discrepancy is a lead with listening review pending. Whole-clip measurements cannot identify the number of spoken digits. Record what two people independently hear before revealing the input or machine readbacks. Keep each listener's entry as a digit string so leading zeroes survive. Distinct IDs alone cannot establish that the reviews were blind.

The private [listening packet](runs/blind) contains anonymous clips. After collecting entries, map each clip through the private `runs/key.json` to a take ID and use its `measurements.pcm_sha256` in a local JSON file. The shape below illustrates the format.

```json
{
  "<pcm hash from the report>": {"listener-a": "004207", "listener-b": "004207"}
}
```

```sh
python3.12 -m kasauti archive --reviews runs/listeners.json > runs/reviewed.json
```

The command recomputes the listener assessment separately from the recognizer counts. A pair of listener readbacks matching the script can overturn a transcription lead. Split votes remain unresolved. Unsupported scripts retain acoustic checks with no asserted spoken fact.

## One-shot capture and offline replay

The initial 80 TTS attempts are spent. Day 2 exercised capture with a local test transport and ran measurement against real saved audio. No metered requests were made. For a later live run, use an enabled voice and export the secret to the server environment. An explicit live opt-in and total budget are required.

```sh
python3.12 -m kasauti capture runs/check "Your OTP is 004207." --speaker "$PRO_SPEAKER" --language en-IN --budget 3 --count 1 --live
python3.12 -m kasauti replay runs/check
```

Reusing the same directory, script, speaker and budget claims the next available attempt. Failed and interrupted slots count. Each take stores the original request, response metadata, WAV when available and the measured result. Replay reads optional Saaras and Whisper sidecars beside audio.wav named audio.stt.json (transcript field) and audio.whisper.json (text field). Running capture alone measures audio and leaves transcription unavailable until supplied. New transcription requests and their cost ledger belong to the Day 3 loop.

## Checks and tradeoffs

The detector tests cover known internal pauses, clipped PCM rails and cut endings with clean, quiet and invalid controls. Flags are heuristics. Scripts that insert pauses exclude affected comparisons. Identical PCM contributes once per condition to the recommendation. The tests also cover restart, budget exhaustion, changed settings, modified WAV headers, leading zeroes and the effect of changing observed transcripts. Pitch, duplicate phrase detection, other fact types and UI testing are outside this milestone.
