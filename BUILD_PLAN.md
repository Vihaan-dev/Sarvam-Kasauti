# Kasauti · 20-hour build plan

Kasauti searches for small edits that make Bulbul v4 Pro produce surprising audio. A judge can hear the evidence, change the input, and replay the experiment. A developer can download the case and run it again after a model update.

## Day 1 · use Bulbul v4 Pro directly

The parent session runs a small manual pilot before designing the harness. Use the preview SDK or a short local request script, server-side credentials and private runs/. Check the enabled voice and current cost with a single WAV request. Check audio quality by listening and inspecting the waveform. Record the request ID, warnings, duration, latency and credits consumed. Stop on an access error.

Use one voice and fixed settings. Try three short paired examples, with two takes per side if credits permit (12 total including the first request).

- Change only the time formatting in “अगली train 9:15 पर आएगी।” versus “अगली train नौ बजकर पंद्रह मिनट पर आएगी।”
- Move [SIGH] from the start of “The code is four seven two.” to immediately before the digits.
- Compare “The gate is closing! Your train leaves at nine fifteen.” with the first sentence wrapped in <shout> and </shout>.

Record manual observations and measurements separately from transcription. The [Day 1 pilot](DAY1.md) records what we could verify, missing listening labels and outstanding billing information. Use the observed variation and warnings to guide the remaining work.

## The judge's first minute

Open directly on a completed, dated experiment with real audio. The top half of the screen has the two scripts with the changed text highlighted, two aligned waveform players, and one plain-language observation generated from the measurements. An illustrative observation would be “The longest pause grew from 240 ms to 1,420 ms in 3 of 4 edited takes.” All counts come from the saved run. Show a label for AI-generated speech and distinguish recorded results from live runs.

- **0–15s** — Hit “Play comparison” to hear the matching regions back to back with a little surrounding speech. Keep original levels for volume comparisons. Allow full playback and switching takes.
- **15–30s** — Click “Show how it was found”. Step through the original line, the edit that triggered a flag, the edits removed during isolation, and the shortest retained example. Each step has playable evidence and raw measurements.
- **30–45s** — Click “Replay pair” to request fresh takes. Display queued, generating, analysing, and complete or failed. Keep earlier evidence accessible while the requests run.
- **45–60s** — Edit a short script, mark an amount or identifier, select a supported voice, and run a bounded search. The activity list shows each edit and why the next one was chosen. Export a case with settings, measurements, and reproduction instructions.

Use one page. A dark navy background, ivory text, amber highlighted regions and a single teal playhead. Put the largest play controls beside the waveforms. Below them, use a compact list sorted by repeatability and severity with filters for voice and check. Stack the players on mobile. Support keyboard playback and textual measurements. If a run produces no flags, show the most changed pair and the observed range. Never substitute a seeded defect for a model finding.

## Technical choices

- Python 3.12 via uv, FastAPI, httpx, Pydantic, NumPy, SciPy and soundfile. Request mono lossless WAV, retain original bytes and sample rate. Measure peaks before any resampling. Use Sarvam REST calls from the server with the key in its environment. Test preview access and billing before launching a batch.
- Vite and vanilla TypeScript, native audio players plus Canvas waveforms from downsampled peaks. One FastAPI process serves the built UI and JSON. Poll run status every two seconds. Node 22.13 is installed. Use npm and commit the lockfile.
- One process with a bounded asyncio queue, a single active search and at most two concurrent provider calls initially. Persist immutable request and result JSON plus WAV files per take in a local directory. Write via temporary file then rename. Restore completed runs on restart and mark interrupted work incomplete. Use unique IDs and preserve fresh reruns. Store failed attempts separately.
- Ship a static replay of a selected run with the same UI for judging. The local app runs live calls. Use synthetic scripts and approved demo audio only in public exports. Keep provider keys and private beta access details server-side. Handle 422 access errors explicitly, honour Retry-After for throttling and cap retries. Count every attempt against the configured budget. Check current credits before increasing the limit.

## What the search actually does

Start with short authored Hindi and Hinglish scripts, two Pro-compatible voices and manually marked facts. Use valid supported tags and settings, native-script numbers or words, punctuation, line breaks and code switching. A mutation records one edit, the expected invariants and the parent ID. Keep typed facts fixed through rewrites. Never pass random generated text off as equivalent. Start with templates, no language model needed.

1. Generate three controls for each starting script and voice. Measure ordinary differences. Explore combinations by applying one valid edit at a time to the seed or a retained example.
2. In ten calls, aim for five diverse new candidates, three neighbours of surprising cases and two confirmation or reduction calls. Reassign empty queues to exploration. Deduplicate requests except intentional repeats. Keep the best few distinct cases by signal, voice and edit type. Randomise ties using a saved seed. Reserve a final replay budget before starting new leads.
3. Score only eligible measurements. Divide the absolute change from the matched control median by the larger of median absolute deviation and a practical floor. Start with 250 ms for pauses, 15% of control speaking duration for timing, 2 dB for level. Use the highest eligible signal to prioritise investigation. Record direction and raw units. Tune against clean repeated takes. A score of 3 starts a replay. The score is a heuristic.
4. Repeat the edited and control requests to reach three takes per side for promising cases. Report counts for both sides. Prioritise a signal recurring in at least two edited takes and zero controls. Treat other cases as intermittent or inconclusive. Keep the unedited control matched to the current shortened text.
5. Try removing unrelated clauses, words and edits while preserving well-formed tags, marked facts and the same measured symptom. Recheck the best shortened pair. Stop at the call cap. Show the shortest observed reproducer, with a link to its original. A failed retry is an API error and earns no audio score.

### Measurements and limits

| Check | Implementation and guard against misleading flags |
|---|---|
| Internal silence | 20 ms RMS windows, adaptive level relative to active speech, merge short gaps, exclude edges. Skip unreliable low-level and near-empty clips. |
| Clipping | Count sustained runs of samples at the PCM rails. Record longest run and timestamp. An isolated peak is weak evidence. |
| Abrupt ending | Compare the last 20 ms level and last sample jump to the active signal. Treat as a candidate when both stand out. |
| Timing | Compare active duration only for matched scripts and pace. Suppress duration and pause comparisons when the edit explicitly introduces pauses or effects. |
| Level | Compare median active-window dBFS for matched neutral delivery and loudness. Skip whole-clip comparisons when intentionally changing expression. |
| Repetition | Compare non-overlapping sequences of spectral features over about 0.5–1 s of active sound. Exclude silence, scripted repeats and steady tones. Save both intervals. Start with injected duplicate segments to set thresholds. |
| Spoken facts | Saaras transcribes the clip. Compare unambiguous times, digit strings and amounts against authored expectations. Record discrepancies separately as transcription flags. Review by ear before attributing to Pro. |

Keep pitch and sentence-level alignment optional. Validate the timestamps available for the chosen Saaras endpoint before using them. Whole-clip transcript flags can use full playback. Collect request IDs, warnings, model, voice, language, pace, codec, raw text, clip ID, seed and timings. Save generated audio because replay may differ.

## Five days × four hours

The 20-hour budget includes review. Agent assignments below share those windows. Day 1 experiments used 12 TTS and 12 STT requests. Review the account balance before expanding the experiment.

| Day | Four-hour allocation | Exit check |
|---|---|---|
| **1 · Dec 25** | 2h direct Pro pilot, 1h paired measurements and transcript review, 1h offline CLI and verification | Saved WAVs and raw transcripts, reproducible measurements, warning inventory and documented uncertainties. See [pilot report](DAY1.md). |
| **2 · Dec 26** | 1h freeze contracts and fixtures, 1h generation and persistence, 2h checks and damaged controls | One command saves and measures fresh takes. Known pauses, clipped peaks and abrupt endings tested against clean repeats. Preserve provider warnings separately. |
| **3 · Dec 27** | 1h edit operators, 1h prioritisation, 1h confirmation and shrinking, 1h budget and cancellation checks | A deterministic fixture reproduces a trigger, shrinks it and stops at the call limit. Retain matched control observations. |
| **4 · Dec 28** | 2h bounded Pro search and confirmation, 1h independent backend acceptance and offline export, 1h first UI implementation | A real export replays offline at hour 15. Start UI after that check. |
| **5 · Dec 29** | 2h waveform playback, history and export controls, 1h UI testing and walkthrough, 1h video, README and feedback | Verify the judge flow, clean start and exported data. Record a demo. Dec 30 is the submission deadline. |

Before Day 2, check actual billing. Use a provisional ceiling of 80 TTS attempts including the first 12, subject to available credits. Of the 68 remaining, reserve 12 for matched controls, 24 for exploration, 12 for targeted edits and 20 for replay or shrinking. Count each attempt. Track transcription separately. Prioritise one voice if the budget is tight.

Cut repetition first if delayed. Retain search, matched replay and minimisation. At hour 15, prioritise a working local demo and a real saved run. A clean run can be shown alongside clearly labelled injected faults that verify the harness.

## Shared implementation contract

The root coordinator owns the initial schemas and one shared fixture. Keep field names stable across workers. Time offsets are milliseconds, duration is in milliseconds, volume in dBFS. All paths are project-relative. Reject unknown case IDs and never accept arbitrary file paths from the client.

- **Case** includes id, parent_id, text, language, model, speaker, settings, expected_facts, edit, eligible_checks and seed.
- **Take** includes id, case_id, request_id, status, audio_url, duration_ms, warnings, transcript, measurements and error. Failed calls have no audio.
- **Finding** includes id, signal, control_take_ids, edited_take_ids, regions_ms keyed by take, raw_values, score, hit_counts, status, original_case_id and smallest_case_id.
- **API** uses POST /runs with script, voice, facts and bounded budget, GET /runs/{id} for state, takes, findings and activity, POST /runs/{id}/replay for a fresh child run, GET /takes/{id}/audio for playback and GET /runs/{id}/export for portable JSON. Provide an in-app stop button through POST /runs/{id}/stop. Stop scheduling new calls and retain completed takes.

## Definition of done

- A first-time developer can follow the README, open a saved run without credentials, and run a small live search with an enabled key.
- A judge can hear a control and an edited take, see the observed flag and repeat counts, inspect the search steps, and download a replayable case.
- Verify detector behaviour with deliberate silence, a duplicated phrase, a hard cut and clipped peaks, alongside clean controls. Report misses and false flags. Test a no-finding run, a timeout, exhausted budget, malformed audio and a replay that changes the outcome.
- The public repo contains setup instructions and a working link or demo video. Submit under Beta Testers. Log public commits on five build days, progress, social posts and feedback using the hackathon instructions. Final submission is separate. Obtain user authorization for publishing, messaging and submission.
- Reference the [hackathon](https://www.sarvam.ai/year-end-hackathon) and the beta guide supplied by the organizer. Verify the current model ID, price, enabled voices and access with the actual account during the pilot.
