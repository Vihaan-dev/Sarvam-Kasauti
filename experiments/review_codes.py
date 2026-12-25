"""Build the private listening packet from the three saved Kasauti rounds. Offline only."""
import csv
import hashlib
import json
from pathlib import Path
import re
import wave

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
SOURCE = RUNS / "sweep"
OUTPUT = RUNS / "review"


def read(file):
    return json.loads(file.read_text(encoding="utf8"))


def digits(text):
    # Scoped to the pilot's short English code utterances and two transcription scripts.
    names = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
             "वन": "1", "टू": "2", "थ्री": "3", "फोर": "4", "फाइव": "5", "सिक्स": "6"}
    words = re.findall(r"[a-z]+|[ऀ-ॿ]+|[0-9]+", text.lower().replace("।", " "))
    return "".join(names.get(w, w if w.isdecimal() else "") for w in words)


def load_batch():
    manifest = []
    for stage in range(1, 4):
        for line in (RUNS / f"round{stage}").read_text().splitlines():
            name, lang, script = line.split("|")
            info = read(SOURCE / f"{name}.json")
            body = info["body"]
            if body["text"] != script or body["language_code"] != lang + "-IN":
                raise ValueError(f"Mismatched request {name}")
            wav = SOURCE / f"{name}.wav"
            with wave.open(str(wav)) as audio:
                if audio.getsampwidth()!=2 or audio.getnchannels()!=1:
                    raise ValueError(f"Unexpected format {name}")
                samples = audio.readframes(audio.getnframes())
                if not samples or len(samples)!=2*audio.getnframes():
                    raise ValueError(f"Incomplete recording {name}")
                ms = round(1000*audio.getnframes()/audio.getframerate())
            stt = SOURCE / f"{name}.stt.json"
            manifest.append(dict(take=name, stage=stage, request=body, request_id=info["request_id"],
                                 warnings=info.get("warnings") or [], duration_ms=ms,
                                 sha256=hashlib.sha256(samples).hexdigest(),
                                 whisper=read(SOURCE / f"{name}.whisper.json")["text"].strip(),
                                 saaras=read(stt)["transcript"] if stt.exists() else None))
    for field in ("request_id","sha256","take"):
        if len(set(row[field] for row in manifest)) != len(manifest):
            raise ValueError(f"Repeated {field} in experiment")
    return manifest


def join_unmodified(names, out):
    with wave.open(str(out), "wb") as dest:
        for index, name in enumerate(names):
            with wave.open(str(SOURCE / (name + ".wav"))) as src:
                fmt = src.getparams()[:3]
                if index == 0:
                    dest.setparams(src.getparams())
                elif fmt != dest.getparams()[:3]:
                    raise ValueError("Mismatched audio formats")
                if index:
                    dest.writeframes(b'\0\0' * src.getframerate())
                dest.writeframes(src.readframes(src.getnframes()))


def main():
    records = load_batch()
    by_name = {r["take"]: r for r in records}
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(records, indent=2, ensure_ascii=False))
    key = read(RUNS / "key.json")
    if sorted(key.values()) != sorted(r["take"] for r in records if r["stage"] == 3):
        raise ValueError("Blinded set differs from final batch")
    sheet = OUTPUT / "blind_counts.csv"
    if not sheet.exists():
        with sheet.open("x", newline="") as f:
            csv.writer(f).writerows([["clip","heard_digits","uncertain"]]+[[k,"",""] for k in key])
    with (OUTPUT / "comparison.csv").open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["clip","take","expected","saaras","whisper","duration_ms","quality_warning"])
        for k,take in sorted(key.items(), key=lambda item:item[1]):
            case = by_name[take]
            if (RUNS / "blind" / (k+".wav")).read_bytes() != (SOURCE/(take+".wav")).read_bytes():
                raise ValueError("Blind copy mismatch")
            out.writerow([k,take,digits(case["request"]["text"]),digits(case["saaras"]),
                          digits(case["whisper"]),case["duration_ms"],bool(case["warnings"])])
    selected = ["hold1_1","hold1_3","hold1_4"]
    if any(by_name[n]["request"] != by_name[selected[0]]["request"] for n in selected):
        raise ValueError("Comparison requires identical request bodies")
    join_unmodified(selected, OUTPUT/"same_request.wav")
    join_unmodified(["hold2_1","hold2_2","hold2_5"], OUTPUT/"grouped.wav")
    print(len(records), "clips,", sum(r['saaras'] is not None for r in records), "second transcripts")
    print("Provider warnings", [r["take"] for r in records if r["warnings"]])


if __name__ == "__main__":
    main()
