"""Local playback. Only allowlisted run files and clips are served. No metered routes."""
from array import array
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit
import wave

from .experiment import read
from .runner import saved_search
from .search import design

WEB = Path("web")
SAVED = Path("runs/sweep")
MANIFEST = Path("fixtures/pair.json")


@lru_cache(maxsize=384)
def waveform(path):
    with wave.open(str(path)) as f:
        samples = array("h", f.readframes(f.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    size = max(1, len(samples)//160)
    return [round(max(map(abs, samples[i:i+size])) / 32768, 4)
            for i in range(0,len(samples),size)][:160]


class Library:
    def __init__(self, root):
        self.runs = {}
        self.clips = {}
        self.lock = threading.Lock()
        self.jobs = {}
        self.live = {}
        self.seed = read(MANIFEST)["seed"]
        if SAVED.is_dir():
            self.publish("archive",saved_search())
        if root.is_dir():
            for result in sorted(root.glob("*/result.json")):
                if result.is_symlink() or result.parent.is_symlink():
                    continue
                run = read(result)
                if run.get("source") == "live" and run.get("takes"):
                    self.publish(result.parent.name,run, result.parent)
                    self.live[result.parent.name] = run["seed"]
        if not self.runs:
            raise ValueError("No local audio. Supply --recordings with a parent of live runs.")

    def publish(self, name, run, folder=None):
        if not re.fullmatch("[a-zA-Z0-9_-]+", name):
            raise ValueError("Invalid run identifier")
        takes = []
        ids = []
        for row in run["takes"]:
            key = row["id"]
            if not re.fullmatch("[a-zA-Z0-9_-]+",key):
                raise ValueError("Invalid take identifier")
            path = folder / key / "audio.wav" if folder else SAVED / (key+".wav")
            item = {k:row[k] for k in ("id","case_id","status","warnings","measurements",
                                        "evidence","transcripts","prism","listening_priority") if k in row}
            if row["status"]=="ok" and path.is_file():
                base = folder or SAVED
                if not path.resolve().is_relative_to(base.resolve()):
                    raise ValueError("Invalid audio location")
                key = f"{name}-{key}"
                self.clips[key] = path
                item.update(audio_url=f"/api/audio/{key}.wav", peaks=waveform(path))
                if row["case_id"] not in ids:
                    ids.append(row["case_id"])
            takes.append(item)
        indexed = {c["id"]:c for c in run["cases"]}
        result = dict(run, id=name, takes=takes, cases=[indexed[i] for i in ids])
        # These six clock clips predate support for transliterated, dotted times.
        # Re-read the original readbacks, keeping the metered run immutable.
        for t in takes:
            case = indexed[t["case_id"]]
            if case.get("fact_type") == "time":
                from .experiment import record
                t["evidence"] = record(t["id"], case, t, self.clips[name+"-"+t["id"]],
                                       t["transcripts"])["evidence"]
                t["rescored"] = True
        with self.lock:
            self.runs[name] = result
        return result

    def start(self, seed, budget):
        if (seed != self.seed or type(budget) is not int or not 3 <= budget <= 20
                or "archive" not in self.runs):
            raise ValueError("Choose the recorded seed and a replay budget of 3 to 20.")
        name = secrets.token_hex(4)
        stop = threading.Event()
        with self.lock:
            if any(not job.is_set() for job in self.jobs.values()):
                raise ValueError("A replay is already active")
            # Retain only the latest replay; paid runs and archive remain available.
            for previous in self.jobs:
                self.runs.pop(previous, None)
            self.jobs = {name:stop}
            self.runs[name] = dict(id=name, source="saved", status="running", seed=seed,
                                   attempts=0,budget=budget,cases=[],takes=[],decisions=[])
        def progress(case, take, phase, reason):
            if stop.wait(.16):
                return
            with self.lock:
                current = self.runs.get(name)
                if current is None:
                    return
                row = next(t for t in self.runs["archive"]["takes"] if t["id"] == take["id"])
                current["takes"].append(row)
                if case not in current["cases"]:
                    current["cases"].append(case)
                current["decisions"].append(dict(case=case,phase=phase,reason=reason))
                current["attempts"] += 1

        def work():
            try:
                result = saved_search(budget=budget, stopped=stop.is_set, on_take=progress)
                if name in self.jobs:
                    self.publish(name,result)
            except Exception:
                with self.lock:
                    if name in self.runs:
                        self.runs[name].update(status="failed",stop_reason="archive_read_error")
            finally:
                stop.set()

        threading.Thread(target=work, daemon=True).start()
        return self.runs[name]


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, kind="application/json", start=0, total=None):
        if kind=="application/json":
            body = json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("X-Content-Type-Options","nosniff")
        if total:
            self.send_header("Accept-Ranges","bytes")
            if status==206:
                self.send_header("Content-Range",f"bytes {start}-{start+len(body)-1}/{total}")
        self.end_headers()
        if self.command!="HEAD":
            self.wfile.write(body)

    def do_GET(self):
        self.handle_request_body(False)

    do_HEAD = do_GET

    def do_POST(self):
        self.handle_request_body(True)

    def handle_request_body(self, post):
        lib = self.server.library
        try:
            host = self.headers.get("Host")
            if host not in {f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}:
                return self.reply(403,dict(error="Use the loopback address"))
            if post and self.headers.get("Origin",f"http://{host}")!=f"http://{host}":
                return self.reply(403,dict(error="Local requests only"))
            url = urlsplit(self.path)
            path = url.path
            if post:
                if path=="/api/search":
                    size = int(self.headers.get("Content-Length",0))
                    if not 0<size<=4096:
                        raise ValueError("Invalid request size")
                    params = json.loads(self.rfile.read(size))
                    if not isinstance(params,dict) or set(params)!={"seed","budget"}:
                        raise ValueError("Use seed and budget for offline search")
                    return self.reply(202,lib.start(**params))
                stop = re.fullmatch(r"/api/runs/([a-f0-9]{8})/stop",path)
                if stop and stop[1] in lib.jobs:
                    lib.jobs[stop[1]].set()
                    return self.reply(200,lib.runs[stop[1]])
            elif path in ("/","/style.css","/app.js"):
                name,typ = {"/":("index.html","text/html"),"/style.css":("style.css","text/css"),
                            "/app.js":("app.js","text/javascript")}[path]
                return self.reply(200,(WEB/name).read_bytes(),typ+"; charset=utf-8")
            elif path=="/api/design":
                text = parse_qs(url.query).get("text",[""])[0]
                if not 1 <= len(text.strip()) <= 500 or len(text)>500:
                    raise ValueError("Enter 1–500 characters")
                return self.reply(200,design(text))
            elif path=="/api/catalog":
                return self.reply(200,dict(saved="archive" in lib.runs, live=lib.live))
            elif path.startswith("/api/runs/") or path=="/api/demo":
                name = path.split("/")[-1] if path!="/api/demo" else next(iter(lib.runs))
                with lib.lock:
                    if name in lib.runs:
                        return self.reply(200,lib.runs[name])
            elif path.startswith("/api/audio/") and path.endswith(".wav"):
                key = path[len("/api/audio/"):-4]
                if key in lib.clips:
                    data = lib.clips[key].read_bytes()
                    total = len(data)
                    span = self.headers.get("Range")
                    if not span:
                        return self.reply(200,data,"audio/wav",0,total)
                    match = re.fullmatch(r"bytes=(\d+)-(\d*)",span)
                    if not match:
                        return self.reply(416,dict(error="Invalid range"))
                    start = int(match[1])
                    end = min(int(match[2])+1,total) if match[2] else total
                    if start>=end:
                        return self.reply(416,dict(error="Out of range"))
                    return self.reply(206,data[start:end],"audio/wav",start,total)
            self.reply(404,dict(error="Unknown local resource"))
        except (OSError,TypeError,KeyError,ValueError):
            self.reply(400,dict(error="Check the request or saved recording."))


def serve(port=8765, recordings=Path("runs/day3")):
    library = Library(recordings)
    server = ThreadingHTTPServer(("127.0.0.1",port), Handler)
    server.library = library
    print(f"Kasauti http://127.0.0.1:{server.server_port}/",flush=True)
    with server:
        server.serve_forever()
