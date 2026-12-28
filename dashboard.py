"""Local Studio UI and a separate signed Meta webhook listener."""

import hashlib
import hmac
import json
import mimetypes
import os
import re
import sqlite3
import tempfile
import threading
import webbrowser
from argparse import Namespace
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import animation
import instagram as ig
import studio
import voices

BASE = Path(__file__).parent
PUBLIC_FILES = {
    "/": "web/index.html", "/app.js": "web/app.js", "/studio.css": "web/studio.css",
    "/mark.png": "assets/mark.png", "/dm-sans.ttf": "motion/fonts/DM-Sans.ttf",
    "/instrument.ttf": "motion/fonts/Instrument-Serif.ttf", "/sample.jpg": "assets/sample.jpg",
}
ASSETS = {
    "reel.mp4": "video/mp4", "cover.png": "image/png", "caption.txt": "text/plain; charset=utf-8",
    "script.txt": "text/plain; charset=utf-8", "subtitles.srt": "application/x-subrip",
    "words.srt": "application/x-subrip", "narration.wav": "audio/wav",
    "timeline.json": "application/json", "plan.json": "application/json", "program.js": "text/plain",
}


def state(db, publish):
    data = studio.library(db)
    data["voices"] = voices.available() if voices.installed() else []
    data["presenters"] = list(animation.PRESENTERS[:-1])
    data["styles"] = list(animation.STYLES)
    data["worker"] = publish
    data["report"] = studio.report(db)
    for draft in data.get("draft", {}).values():
        try:
            contents, plan, program = studio.draft_sources(Path(draft.pop("file")))
            draft["version"] = studio.version(contents, program)
            draft["approved"] = draft["version"] == draft["approved"]
            draft["caption"] = plan["caption"]
            draft["voice"] = plan.get("voice", "")
            draft["speed"] = plan.get("speed", "")
            draft["scenes"] = [{"text": item["text"], "narration": item.get("narration", item["text"]),
                                "art": item.get("art", "headline")} for item in plan["scenes"]]
        except (OSError, ValueError, KeyError):
            draft.update(approved=False, scenes=[], error="The source plan or program is unavailable.")
    for item in data.get("export", {}).values():
        path = Path(item.pop("path"))
        item["files"] = [file for file in ASSETS if (path / file).is_file()]
        if (path / "timeline.json").is_file():
            timeline = studio.read_object(path / "timeline.json")
            item["seconds"] = sum(s["frames"] for s in timeline["scenes"]) / timeline["fps"]
    for item in data.get("account", {}).values():
        item["active"] = bool(os.environ.get(item.pop("token_env")))
    for item in data.get("media", {}).values():
        item.pop("file", None)
    return data


def render_args(name):
    return Namespace(name=name, voice=None, speak=None, silent=False, speed=None, motion=False,
                     preview=False, kokoro=None, presenter=None, font=None, style=None, word_captions=False)


def voice_options(data, target):
    for key in ("voice", "speed"):
        if key in data:
            target.pop(key, None)
    if data.get("voice"):
        if data["voice"] not in voices.available():
            raise ValueError("Select a local voice.")
        target["voice"] = data["voice"]
    if data.get("speed"):
        speed = float(data["speed"])
        if not 0.5 <= speed <= 2:
            raise ValueError("Voice speed must be between 0.5 and 2.")
        target["speed"] = speed


def save_script(db, root, name, fields):
    from reel import required_text

    original = None
    if fields.get("version"):
        original = ig.get_record(db, "draft", name)
        contents, plan, program = studio.draft_sources(Path(original["file"]))
        if studio.version(contents, program) != fields["version"]:
            raise ValueError("The script changed. Refresh and review the new version.")
    else:
        if db.execute("SELECT 1 FROM library WHERE kind='draft' AND name=?", (name,)).fetchone():
            raise ValueError("Choose another ID for this script.")
        plan = {"renderer": "motion", "scenes": []}
    plan["title"] = required_text(fields["title"], "Title", 120)
    plan["caption"] = required_text(fields["caption"], "Caption", 2200)
    voice_options(fields, plan)
    scenes = fields["scenes"]
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 30:
        raise ValueError("Use 1–30 scenes.")
    if original and len(scenes) != len(plan["scenes"]):
        raise ValueError("The scene count changed. Refresh the editor.")
    for index, scene in enumerate(scenes):
        line = required_text(scene["narration"], "Narration", 350)
        if original:
            entry = plan["scenes"][index]
            if line != entry.get("narration", entry["text"]):
                # Drop sound cues for words that are no longer in the script.
                words = {re.sub(r"\W", "", word).lower() for word in line.split()}
                entry["effects"] = [effect for effect in entry.get("effects", [])
                                    if not isinstance(effect["at"], str) or
                                    re.sub(r"\W", "", effect["at"]).lower() in words]
                entry.pop("breaks", None)
        else:
            entry = {"art": "headline"}
            if scene.get("media"):
                media = ig.get_record(db, "media", scene["media"])
                entry[media["type"]] = media["file"]
                entry["art"] = "photo"
            plan["scenes"].append(entry)
        entry["text"] = required_text(scene["text"], "Headline", 140)
        entry["narration"] = line
    brand = fields.get("brand") or None
    if brand:
        ig.get_record(db, "brand", brand)
    when = ig.date_with_zone(fields["when"]) if fields.get("when") else None
    studio.store_draft(db, root, name, plan, brand, when, original.get("test") if original else None)


def action(db, root, data):
    from reel import required_text

    task = data["action"]
    name = studio.identifier(data.get("name", "workbench"))
    if task == "idea":
        studio.save_idea(db, name, data["text"], data.get("brand") or None)
    elif task == "reference":
        reference = {"title": required_text(data["title"], "Title", 180),
                     "url": ig.https_url(data["url"]), "notes": str(data.get("notes", ""))[:6000]}
        with db:
            ig.put_record(db, "reference", name, reference)
    elif task == "brand":
        brand = {key: data[key] for key in ("name", "style", "voice", "audience", "tone", "byline")}
        brand["name"] = required_text(data["title"], "Brand", 150)
        voice_options(data, brand)
        if data.get("presenter"):
            if data["presenter"] not in animation.PRESENTERS:
                raise ValueError("Choose a presenter from the list.")
            brand["presenter"] = data["presenter"]
        brand["colors"] = {"accent": data["accent"]}
        animation.validate_motion({**brand, "scenes": []}, root)
        with db:
            ig.put_record(db, "brand", name, brand)
    elif task == "save":
        save_script(db, root, name, data)
    elif task == "demo":
        studio.demo(render_args("demo-" + uuid4().hex[:7]), db, root)
    elif task == "approve":
        studio.approve(Namespace(name=name, expected=data["version"]), db, root)
    elif task == "build":
        studio.build(render_args(name), db, root)
    elif task == "cancel":
        studio.manage_job(Namespace(studio_action="cancel", job=int(data["job"])), db, root)
    elif task == "schedule":
        if data.get("trial") not in ("", "MANUAL", "SS_PERFORMANCE"):
            raise ValueError("Invalid trial strategy.")
        studio.schedule(Namespace(name=name, account=data["account"], when=data["when"],
                                  video_url=data["video_url"], cover_url=data.get("cover_url"),
                                  s3_bucket=None, trial=data.get("trial"), ai_label=bool(data.get("ai_label"))), db, root)
    elif task == "insights":
        ig.refresh_insights(db, data["account"], 20)
    else:
        raise ValueError("Unknown Studio action.")


def process_jobs(database, stop):
    with closing(ig.connect(database)) as db:
        while not stop.is_set():
            try:
                if not ig.handle_due(db):
                    stop.wait(5)
            except sqlite3.OperationalError:
                stop.wait(5)


def run_server(database, port, *, webhook, publish=False, launch=False):
    if webhook:
        secret = os.environ.get("IG_WEBHOOK_APP_SECRET", "")
        verify = os.environ.get("IG_WEBHOOK_VERIFY_TOKEN", "")
        if not secret or not verify:
            raise ValueError("Set IG_WEBHOOK_APP_SECRET and IG_WEBHOOK_VERIFY_TOKEN.")
    root = database.parent
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def allowed_host(self):
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def response(self, code, data=b"", mime="text/plain; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; "
                             "img-src 'self'; media-src 'self' blob:; font-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urlsplit(self.path)
            if webhook:
                values = parse_qs(url.query)
                provided = values.get("hub.verify_token", [""])[0]
                challenge = values.get("hub.challenge", [""])[0]
                if (url.path == "/meta" and values.get("hub.mode") == ["subscribe"]
                        and challenge.isdecimal()
                        and hmac.compare_digest(provided.encode(), verify.encode())):
                    self.response(200, challenge.encode())
                else:
                    self.response(403)
                return
            if not self.allowed_host():
                self.response(403)
                return
            if url.path in PUBLIC_FILES:
                path = BASE / PUBLIC_FILES[url.path]
                mime = "text/javascript" if path.suffix == ".js" else mimetypes.guess_type(path)[0]
                self.response(200, path.read_bytes(), mime or "application/octet-stream")
                return
            with closing(ig.connect(database)) as db:
                if url.path == "/api":
                    self.response(200, json.dumps(state(db, publish)).encode(), "application/json")
                    return
                match = re.fullmatch(r"/asset/([a-zA-Z0-9_-]+)/([a-z.0-9]+)", url.path)
                media = re.fullmatch(r"/media/([a-zA-Z0-9_-]+)", url.path)
                try:
                    if match and match[2] in ASSETS:
                        record = ig.get_record(db, "export", match[1])
                        path = Path(record["path"]) / match[2]
                        if path.is_file():
                            self.send_asset(path, ASSETS[match[2]])
                            return
                    if media:
                        path = Path(ig.get_record(db, "media", media[1])["file"])
                        if path.is_file():
                            self.send_asset(path, mimetypes.guess_type(path)[0] or "application/octet-stream")
                            return
                except ValueError:
                    pass
            self.response(404)

        def send_asset(self, path, mime):
            size = path.stat().st_size
            first, last, partial = 0, size - 1, False
            header = self.headers.get("Range")
            if header:
                match = re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})", header)
                if not match or not any(match.groups()):
                    self.response(416)
                    return
                start, end = match.groups()
                if start:
                    first = int(start)
                    if end:
                        last = min(last, int(end))
                else:
                    first = max(0, size - int(end))
                if not 0 <= first <= last:
                    self.response(416)
                    return
                partial = True
            remaining = last - first + 1
            self.send_response(206 if partial else 200)
            self.send_header("Content-Type", mime)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(remaining))
            if partial:
                self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
            self.end_headers()
            with path.open("rb") as file:
                file.seek(first)
                while remaining:
                    block = file.read(min(remaining, 65536))
                    if not block:
                        break
                    try:
                        self.wfile.write(block)
                    except (BrokenPipeError, ConnectionResetError):
                        break
                    remaining -= len(block)

        def do_POST(self):
            if webhook:
                if self.path != "/meta":
                    self.response(404)
                    return
            elif (not self.allowed_host() or self.headers.get("Origin") != "http://" + self.headers["Host"]
                  or self.headers.get("X-Reel-Workbench") != "studio"):
                self.response(403)
                return
            upload = None if webhook else re.fullmatch(r"/upload/([A-Za-z0-9_-]+)(\.[a-z]+)", self.path)
            length = self.headers.get("Content-Length", "")
            limit = 250_000_000 if upload else 1_048_576
            if not length.isdecimal() or len(length) > 9 or not 0 < int(length) <= limit:
                self.response(400, b"Missing or oversized request.")
                return
            self.connection.settimeout(25)
            try:
                with closing(ig.connect(database)) as db:
                    if upload:
                        with tempfile.TemporaryDirectory(dir=root) as folder:
                            path = Path(folder) / ("file" + upload[2])
                            remaining = int(length)
                            with path.open("wb") as file:
                                while remaining:
                                    part = self.rfile.read(min(remaining, 65536))
                                    if not part:
                                        raise ValueError("Upload ended early.")
                                    file.write(part)
                                    remaining -= len(part)
                            studio.save_media(db, root, upload[1], path)
                    else:
                        raw = self.rfile.read(int(length))
                        if webhook:
                            digest = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
                            signature = self.headers.get("X-Hub-Signature-256", "")
                            if not hmac.compare_digest(signature.encode(), digest.encode()):
                                self.response(403)
                                return
                            ig.ingest_comments(db, json.loads(raw))
                        elif self.path == "/audition":
                            from reel import required_text
                            payload = json.loads(raw)
                            line = required_text(payload["text"], "Sample", 180)
                            with lock, tempfile.TemporaryDirectory(dir=root) as folder:
                                narrator = voices.Narrator(payload["voice"], float(payload["speed"]))
                                samples, _ = narrator.speak(line)
                                path = Path(folder) / "voice.wav"
                                voices.write_audio(path, samples)
                                self.response(200, path.read_bytes(), "audio/wav")
                            return
                        elif self.path == "/action":
                            with lock:
                                action(db, root, json.loads(raw))
                        else:
                            self.response(404)
                            return
            except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError, sqlite3.Error) as error:
                self.response(400, b"Invalid event." if webhook else str(error).encode())
                return
            self.response(200, b"OK")

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        port = server.server_port
        address = f"http://127.0.0.1:{port}" + ("/meta" if webhook else "")
        print(address, flush=True)
        stop = threading.Event()
        if publish:
            threading.Thread(target=process_jobs, args=(database, stop), daemon=True).start()
        if launch:
            webbrowser.open(address)
        try:
            server.serve_forever()
        finally:
            stop.set()
