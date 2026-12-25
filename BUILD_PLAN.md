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

## From a normal sentence to a benchmark

**Day 2 implementation.** Enter “Your OTP is 004207.” Extract the single digit sequence as text so the leading zeroes survive. Freeze the phrase, model, voice, language and settings. Create a control, alternative renderings and stress inputs. Save the expected digits on each case. Stress edits can intentionally change the value. A comma or a deliberate repetition disables timing checks where the pause or extra syllables were requested. Unsupported prose gets punctuation experiments and acoustic checks only. The first grammar recognises simple English or Roman Hinglish OTP, PIN and code readbacks. Use synthetic codes for the public demo.

### How the next input is chosen

1. Get three distinct baseline recordings. A duplicate audio hash adds no new evidence. Start with one variant per edit family at the original digit length. Prefer coverage of untried families when there is no lead.
2. Compare each case to a matched control. Compute the difference in rates of shared readback mismatches. Independently score eligible acoustic shifts using the control median and median absolute deviation, with floors of 250 ms for gaps, 15 percent for active duration and 2 dB for level. Keep raw units. An acoustic score of three triggers a rerun. A shared wrong read triggers a second take. Use the greater of the acoustic score or three times the positive mismatch-rate gap as a queue priority. This is a heuristic.
3. Before attributing a lead to the edit, ensure three distinct matched controls and repeat the exact edited request. Two shared mismatches among at least three observations can justify looking deeper when the control rate is lower. Keep the readbacks for each take. Disagreements enter the listening queue. Human evidence can suppress a false lead.
4. Preserve the digits while changing just their rendering, e.g. words to spaced digits or grouped words. If evidence points to repeated digit words, try one fewer repetition and author the shorter expectation. Pair the shorter probe with a varied code of that length. Record the parent, evidence and reason at every decision. A shorter case must reproduce before we call it a smaller trigger.
5. Day 2 runs this policy as offline next-request advice using successively revealed stored takes. Historical generation order was manual. Day 3 will execute the recommendation inside a bounded loop, precharge attempts, stop after cancellation or exhaustion, and isolate the smallest observed trigger. Reserve confirmation calls outside discovery, alternate fresh control and edit requests, and report both denominators. Failures in the provider or invalid WAVs stay outside the score.

### How the harness avoids memorising the demo

A digit grammar supplies the expected answer independently of any recognizer. Only the edit families and comparison rules are hand-authored. Six repeated ones is one possible probe. For example, an input beginning with 8 produces a family centred on 8. A scripted change in the number is always labelled stress. If the caller requires verbatim factual preservation, restrict the pool to preserving edits. For unsupported inputs, limit scoring to acoustics. On Day 3 add a second family for times using authored equivalents, with ambiguous readings sent for clarification.

On Day 3 hold out a different digit and a second sentence from all tuning. Compare guided and round-robin selection on identical precomputed outcomes with equal attempt budgets. Test no fault, an isolated recognizer mistake and a recurring injected edit. Record calls to first candidate, resolved false leads, shortest replayed case and calls lost to transport. Keep one out of five exploratory slots for unrelated edits. Reject duplicate requests during exploration, then allow them deliberately during replay. Use a separate randomised confirmation set after the search freezes its candidate. Preserve renderings, controls and listeners even if a follow-up is clean. On Day 4 use the same protocol for fresh live tests.

### Distinguish a synthesis lead from a recognition error

Store raw transcripts and digits separately. A single transcript or a provider warning is weak evidence. A shared mismatch is a listening candidate. Repeated recognizer errors are possible on repeated words, even when both recognizers agree. For consequential flags, collect independent blind typed readbacks from two people, keyed by recording hash and distinct reviewer ID. Agreement with the expected digits points to a recognition issue when the machines differ. Agreement on a different value supports an audible discrepancy. Listener disagreement stays unresolved. Require comparison with the exact input, fresh control replays and listening review before including a verified issue in beta feedback. Provider warnings never vote. Use genuine blinded listener entries only.

### Product demo

Start with a varied code, reveal the adaptive decisions, play a matched pair with labels hidden, and let judges enter what they heard before they see the transcripts. Show the same prompt across multiple takes, then the best observed formatting alternative with its sample size. A changed outcome on a rerun is part of the evidence. Keep observed runs and hypothetical recommendations clearly labelled. See [Day 2 verification](DAY2.md).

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

The 20-hour budget includes review. Agent assignments below share those windows. The pilot and follow-up used 80 TTS and 64 STT requests in total. The original 80-generation allocation is spent. Day 2 uses saved takes and injected transports. Review the account balance before expanding the experiment.

| Day | Four-hour allocation | Exit check |
|---|---|---|
| **1 · Dec 25** | 2h direct Pro pilot, 1h paired measurements and transcript review, 1h offline CLI and verification | Saved WAVs and raw transcripts, reproducible measurements, warning inventory and documented uncertainties. See [pilot report](DAY1.md). |
| **2 · Dec 26** | 1h contracts and benchmark design, 1h capture and replay, 2h evidence and injected faults | One command saves and measures fresh takes. Known pauses, clipped peaks and abrupt endings tested against clean repeats. Preserve provider warnings separately. |
| **3 · Dec 27** | 1h feed edits into the runner, 1h scheduling and ledger, 1h fresh confirmation and shrinking, 1h cancellation and replay checks | A deterministic fixture reproduces a trigger, shrinks it and stops at the call limit. Retain matched control observations. |
| **4 · Dec 28** | 2h bounded Pro search and confirmation, 1h independent backend acceptance and offline export, 1h first UI implementation | A real export replays offline at hour 15. Start UI after that check. |
| **5 · Dec 29** | 2h waveform playback, history and export controls, 1h UI testing and walkthrough, 1h video, README and feedback | Verify the judge flow, clean start and exported data. Record a demo. Dec 30 is the submission deadline. |

For the Day 4 live run, first check beta credit usage and agree on a new cap. Record synthesis and recognition attempts separately, including throttles, interrupted requests and failed calls. Reserve part of the cap for fresh confirmations. Reuse the saved experiment for offline demos.

Cut detection of unrequested duplicated audio first if delayed. Keep deliberate repeated-digit stress tests. Retain search, matched replay and minimisation. At hour 15, prioritise a working local demo and a real saved run. A clean run can be shown alongside clearly labelled injected faults that verify the harness.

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
