# Kasauti · code readback investigation

The strongest demo candidate is a six-digit synthetic code. In five fresh takes of **The code is one one one one one one.**, the two recognizers independently agreed on 111111 once, 11111 once and 1111111 once. They disagreed on two takes. A listener should adjudicate each take before we attribute a spoken digit error to the synthesizer.

## Listen first

[Play three takes of the identical request](../runs/review/same_request.wav). The only edit is one second of inserted silence between intact recordings. Count each take before reading the evidence. Compare [three comma-grouped takes](../runs/review/grouped.wav). For blind review use the [20 anonymous originals](../runs/blind) and [empty listening sheet](../runs/review/blind_counts.csv). The anonymous set covers the full final round. The two shorter reels were selected after seeing outcomes.

## What the search found

I used one Bulbul v4 Pro voice, fixed settings and short synthetic prompts. I picked the next tests after looking at the previous round. This documents a manual search. The adaptive search engine is still scheduled for Day 3.

1. **24 generations.** Compared sound placement, negation, leading zero codes, dates and amounts in mixed scripts, repeated digits and varied codes. Local Whisper returned five ones for six spaced digits. Some Hindi amount transcripts also looked suspicious.
2. **24 generations.** Replayed the suspect prompts, varied repetition length, and tested signs, decimal rupees, zero paise positions and Indian separators. Saaras recovered the expected Hindi amounts where Whisper misread even spelled-out controls. The recognizers disagreed on several repeated-code cases. That led to a focused test.
3. **20 fresh generations.** Five interleaved blocks of four prompts, matched model, speaker, en-IN and WAV output. Each began with “The code is”. Each was read independently by Saaras and local Whisper base. No sales, financial, or account data was used.

| Code input | Saaras matches | Whisper matches | Both match | Both give same unexpected digits | Disagree |
|---|---:|---:|---:|---:|---:|
| 1 1 1 1 1 1 | 4/5 | 4/5 | 3/5 | 0/5 | 2/5 |
| one one one one one one | 2/5 | 2/5 | 1/5 | 2/5 | 2/5 |
| one one one, one one one | 2/5 | 1/5 | 1/5 | 1/5 | 3/5 |
| one two three four five six | 5/5 | 5/5 | 5/5 | 0/5 | 0/5 |

These are transcript recovery counts. Both engines can miscount repetitions. We picked this family after an exploratory sweep. This small experiment supports testing identical requests several times with one voice. It cannot estimate reliability across voices or quantify model-wide error rates. None of the 20 final takes returned provider warnings.

## Evidence for the listening reel

A Sol evaluator examined anonymised clips in sorted order without access to scripts or transcripts. Its table uses one-based row numbers. The WAV filenames start at clip00. A second Sol agent ran an offline alternate decoding of the same anonymised WAVs. This is an additional read of Whisper base, not a third independent recognizer. Direct model audio input was unavailable. The following counts are provisional.

| Order | Original | Blind ID | Saaras | Whisper | Blind acoustic syllable estimate |
|---|---|---|---|---|---|
| A | [hold1_1](../runs/sweep/hold1_1.wav) | clip09 | 6 | 6 | 5–6 |
| B | [hold1_3](../runs/sweep/hold1_3.wav) | clip01 | 5 | 5 | 4 |
| C | [hold1_4](../runs/sweep/hold1_4.wav) | clip08 | 7 | 7 | 6 |

The additional spectral inspection located four pronounced vowel peaks near 0.98, 1.28, 1.63 and 1.87 seconds in B. Counting speech pulses is fallible. The [grouped take](../runs/sweep/hold2_1.wav) has seven digits in Saaras and eight in Whisper. The acoustic reviewer found two groups of three. Recognition can drift even when grouping looks right. See the [blind review](../runs/blind_eval_worker.md) and [blind decoding](../runs/blind_test_agent.md). The blind reviewer and the first inspection disagree on C, so play that take before assigning a verdict.

## Second lead and negative results

Moving a sigh to the middle of the original pilot triggered two quality warnings. The new English leading-zero pair produced zero in both positions. The Hindi OTP sentence generated warnings even with no sigh, at the beginning and in the middle, while the numeric form 0407 had no warning. This weakens the broad sigh hypothesis. All four new OTP transcripts preserved the intended digits according to local Whisper. The negation and signed temperature cases offered no clear defect. The provider issued four quality warnings in 68 new calls. Treat them as metadata.

## Product decisions

- Give a judge an ordinary code to start with. Mutate one property at a time, including digit diversity, words vs digits and grouping. Preserve a canonical string so leading zeroes count. Show which edits preserve digits and which deliberately change the code.
- Rerun exactly the same request before trying more edits. Keep every take and label the observed recovery fraction. This makes variability visible even if a fresh run succeeds.
- Let listeners enter what they hear before seeing transcripts. Surface disagreement between listeners, recognizers and counts. Save matched examples and request IDs for feedback.
- Try a candidate rewrite such as spaced digits on fresh matched controls. Keep the evidence per voice and setting. The small sample gives no guarantee of a repair.

## Reproduce the offline review

Run `python3.12 experiments/review_codes.py` from the project root. It reads the ignored files in runs/ and performs zero provider calls. The original three request lists are in runs/round1 through runs/round3. The [private evidence file](../runs/review/evidence.json) contains request settings, warning data, hashes and raw transcripts. The [comparison CSV](../runs/review/comparison.csv) provides the 20 unblinded outcomes. Raw private WAVs and response data stay under runs/. The extraction rules cover only this experiment's code strings.

This follow-up used 68 new Pro generations, 52 new Saaras requests, and 68 local Whisper decodes. With the pilot that reaches the 80-generation planning ceiling. Actual billed beta usage is unavailable in these responses.
