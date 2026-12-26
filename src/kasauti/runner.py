"""Shared search entry points. No paid calls outside the live transport."""
import os
import sys
from collections import defaultdict, deque
from pathlib import Path
import json
import time
import urllib.error

from .contracts import Voice
from .decisions import compare_reads
from .experiment import archive, read, record, save
from .voice import generate


def saved_search(*, manifest=Path("fixtures/pair.json"), directory=Path("runs/sweep"),
                 budget=20, stopped=lambda: False, on_take=None, reviews=None):
    from .search.loop import run_search

    seed = read(manifest)["seed"]
    snapshot = archive(manifest, directory, seed, reviews)
    pool = defaultdict(deque)
    scripts = {case["id"]: case["text"] for case in snapshot["cases"]}
    for row in snapshot["takes"]:
        pool[scripts[row["case_id"]]].append(row)

    def ask(case, phase, reason):
        if not pool.get(case["text"]):
            raise ValueError("No unused saved clip for the chosen request")
        row = pool[case["text"]].popleft()
        if row["case_id"] != case["id"]:
            raise ValueError("Archived case does not match design")
        if on_take:
            on_take(case, row, phase, reason)
        return row

    result = run_search(seed, ask, budget=budget, stopped=stopped,
                        available={k:len(v) for k,v in pool.items()})
    from .search import design
    from .search.triage import next_probe

    if result["takes"]:
        result["next_probe"] = next_probe(design(seed), result["takes"])
    return dict(result, seed=seed, source="saved", budget=budget, settings=snapshot["settings"],
                attempts=len(result["takes"]), calls={}, status="stopped" if stopped() else "completed")


class Ledger:
    """Claim numbered slots by exclusive create, even if a process dies mid-call."""
    def __init__(self, root, caps, stopped):
        self.path = root / "attempts"
        self.path.mkdir(exist_ok=True)
        self.caps = caps
        self.stopped = stopped

    def counts(self):
        return {kind: len(list(self.path.glob(f"{kind}-*.json"))) for kind in self.caps}

    def call(self, kind, take_id, action):
        for index in range(1, self.caps[kind] + 1):
            if self.stopped():
                raise RuntimeError("cancelled")
            slot = self.path / f"{kind}-{index:03d}.json"
            info = dict(kind=kind, take_id=take_id, status="reserved", time=time.time())
            try:
                with slot.open("x") as f:
                    json.dump(info, f)
            except FileExistsError:
                continue
            try:
                result = action()
                info.update(status=result.get("status","ok"), request_id=result.get("request_id"),
                            error=result.get("error"))
                return result
            except Exception as exc:
                info.update(status="failed", error=type(exc).__name__)
                if getattr(exc,"http_status",None):
                    info["http_status"] = exc.http_status
                if isinstance(exc, urllib.error.HTTPError):
                    info["http_status"] = exc.code
                raise
            finally:
                info["seconds"] = round(time.time() - info["time"], 3)
                save(slot, info)
        raise RuntimeError(f"{kind} budget exhausted")


def live_search(folder, voice, seed, *, budget, prism_cap=0, stopped=lambda:False,
                tts=None, stt=None, local=None, decisions=None, preserve_only=False):
    from .search.loop import run_search
    from .voice.recognition import transcribe, whisper_local

    if not 1 <= budget <= 80 or not 0 <= prism_cap <= budget:
        raise ValueError("Use a generation cap of 1–80 and a Prism cap within that budget.")
    if not os.environ.get("SARVAM_API_KEY") and tts is None:
        raise ValueError("Missing SARVAM_API_KEY")
    voice.request(seed)
    folder.mkdir(parents=True, exist_ok=False)
    caps = dict(tts=budget, stt=budget, decisions=prism_cap)
    save(folder/"config.json", dict(seed=seed, settings=voice.request(seed), limits=caps,
                                    preserve_only=preserve_only))
    ledger = Ledger(folder, caps, stopped)
    events = []
    aborted = None

    def ask(case, phase, reason):
        nonlocal aborted
        if aborted or stopped():
            raise RuntimeError(aborted or "cancelled")
        name = f"take-{len(events)+1:03d}"
        dest = folder/name
        body = voice.request(case["text"])
        event = dict(id=name, case=case, phase=phase, reason=reason)
        events.append(event)
        save(folder/"events.json", events)
        meta = ledger.call("tts", name, lambda:generate(body,dest,transport=tts))
        lines = {}
        wav = dest/"audio.wav"
        item = record(name, case, meta, wav, lines)
        if item["status"] != "ok":
            aborted = "generation_failed"
        if item["status"] == "ok" and case["expected_digits"] and not stopped():
            try:
                local_text = (local(wav, voice.language_code) if local else
                              whisper_local(wav, voice.language_code, stopped=stopped))
                lines["whisper"] = local_text
                save(dest/"audio.whisper.json",dict(text=local_text))
                if not stopped():
                    stt_result = ledger.call("stt",name,lambda:(stt or transcribe)(wav,voice.language_code))
                    save(dest/"audio.stt.json",stt_result)
                    lines["saaras"] = stt_result["transcript"]
                item = record(name,case,meta,wav,lines)
            except Exception as exc:
                item = record(name, case, meta, wav, lines)
                aborted = "readback_failed"
                item.update(status=aborted,error=type(exc).__name__)
        evidence = item["evidence"]
        if (item["status"]=="ok" and all(lines.get(k,"").strip() for k in ("saaras","whisper"))
                and not case.get("fact_type") and evidence["status"] in
            {"recognizers_disagree","shared_mismatch","single_read","unavailable"}
                and ledger.counts()["decisions"]<prism_cap and not stopped()):
            try:
                opinion = ledger.call("decisions",name,lambda:compare_reads(lines,transport=decisions))
                item["prism"] = opinion
                item["listening_priority"] = ("check_readers" if opinion["choice"]=="different"
                                              else "check_audio" if opinion["choice"]=="same"
                                              else "manual_review")
            except Exception as exc:
                item["prism"] = dict(error=type(exc).__name__)
        save(dest/"take.json",item)
        print(f"{name} {phase} {case['edit']} · {item['status']} · {evidence['status']} "
              f"{item.get('prism',{}).get('choice','')}",flush=True, file=sys.stderr)
        return item

    def stop():
        return bool(aborted) or stopped()

    result = run_search(seed, ask, budget=budget, stopped=stop, preserve_only=preserve_only)
    if aborted and not stopped():
        result["stop_reason"] = aborted
    result.update(seed=seed, source="live", budget=budget, calls=ledger.counts(), attempts=len(events),
                  settings=voice.request(seed), status="stopped" if stopped() else "failed" if aborted else "completed")
    save(folder/"result.json",result)
    return result
