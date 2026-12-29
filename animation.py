"""Frame-accurate Canvas renderer. The browser never receives a project path or a network connection."""

import base64
import io
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

import voices

ASSETS = Path(__file__).parent / "motion"
STYLES = ("paper", "studio", "blueprint", "punch", "botanical", "violet", "clay", "midnight")
PRESENTERS = ("pip", "dot", "luna", "kit", "sol", "bea", "max", "remy", "cartoon")
SHADES = {"paper", "ink", "accent", "tint", "muted", "warm", "good", "white"}
FPS = 30
SAMPLES_PER_FRAME = voices.SAMPLE_RATE // FPS


def validate_motion(plan, base):
    if plan.get("style", "paper") not in STYLES:
        raise ValueError("Choose a supported style: " + ", ".join(STYLES))
    colors = plan.get("colors", {})
    if not isinstance(colors, dict) or not all(
        key in SHADES and isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value)
        for key, value in colors.items()
    ):
        raise ValueError("Use named theme colors with six-digit hex values.")
    if "program" in plan:
        program = plan["program"]
        if not isinstance(program, str) or not program.endswith(".js") or not (base / program).is_file():
            raise ValueError("program must point to a local JavaScript scene file.")
    if not isinstance(plan.get("byline", ""), str) or len(plan.get("byline", "")) > 70:
        raise ValueError("Use a short byline of up to 70 characters.")
    if not isinstance(plan.get("captions", True), bool):
        raise ValueError("captions must be true or false.")
    for index, scene in enumerate(plan["scenes"], 1):
        if scene.get("transition", "pop") not in ("pop", "slide", "cut"):
            raise ValueError(f"Scene {index} transition must be pop, slide or cut.")
        if not isinstance(scene.get("art", ""), str):
            raise ValueError(f"Scene {index} art must name a drawing program.")
        if not isinstance(scene.get("data", {}), dict):
            raise ValueError(f"Scene {index} data must be an object.")
        for field, typ in (("emphasis", str), ("breaks", int)):
            values = scene.get(field, [])
            if not isinstance(values, list) or any(type(value) is not typ for value in values):
                raise ValueError(f"Scene {index} has invalid {field}.")
        if "clip" in scene:
            clip = scene["clip"]
            if "image" in scene or not isinstance(clip, str) or not (base / clip).is_file():
                raise ValueError(f"Scene {index} needs one valid clip or image.")
        if "effects" in scene:
            effects = scene["effects"]
            if not isinstance(effects, list) or len(effects) > 40:
                raise ValueError(f"Scene {index} needs a list of at most 40 sound effects.")
            for entry in effects:
                if not isinstance(entry, dict) or entry.get("sound") not in ("click", "paper", "pop", "sweep", "tap"):
                    raise ValueError(f"Scene {index} has an unknown effect.")
                if type(entry.get("at")) not in (float, int, str):
                    raise ValueError("Each sound needs a cue word or time in seconds.")


def encode(data):
    return base64.b64encode(data).decode("ascii")


def photo_bytes(path):
    from PIL import Image, ImageOps

    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        image.thumbnail((2000, 2200))
        buffer = io.BytesIO()
        image.convert("RGBA").save(buffer, format="PNG")
        return encode(buffer.getvalue())


def font_assets(font):
    fonts = ASSETS / "fonts"
    return [
        {"name": "Sans", "file": encode((Path(font) if font else fonts / "DM-Sans.ttf").read_bytes()),
         "options": {"weight": "100 1000"}},
        {"name": "Serif", "file": encode((fonts / "Instrument-Serif.ttf").read_bytes()),
         "options": {"style": "italic"}},
        {"name": "Mono", "file": encode((fonts / "Space-Mono.ttf").read_bytes()), "options": {}},
    ]


def effect_audio(name):
    """Short nonmusical impacts and swishes, generated at the output sample rate."""
    import numpy as np

    seconds = {"paper": 0.14, "tap": 0.09, "sweep": 0.31, "click": 0.052, "pop": 0.12}[name]
    t = np.arange(round(voices.SAMPLE_RATE * seconds)) / voices.SAMPLE_RATE
    noise = np.random.default_rng(73).normal(size=len(t))
    if name == "pop":
        impulse = np.sin(2 * np.pi * (610 * t - 1960 * t ** 2))
        return impulse * np.exp(-40 * t) * 0.12
    if name == "tap":
        impulse = np.sin(2 * np.pi * (175 * t - 520 * t ** 2))
        return (impulse + noise * 0.35) * np.exp(-59 * t) * 0.095
    if name == "click":
        return noise * np.exp(-160 * t) * 0.09
    filtered = np.convolve(noise, np.ones(14) / 14, mode="same")
    return filtered * np.sin(t * np.pi / seconds) ** 2 * (0.095 if name == "sweep" else 0.14)


def mix_effects(samples, scenes):
    mixed = samples.copy()
    for scene in scenes:
        for effect in scene.get("effects", []):
            at = effect["at"]
            if isinstance(at, str):
                key = re.sub(r"\W", "", at).casefold()
                at = next((word["start"] for word in scene["words"]
                           if re.sub(r"\W", "", word["text"]).casefold() == key), None)
            if at is None or not 0 <= at < scene["frames"] / FPS:
                raise ValueError(f"Sound cue {effect['at']!r} is outside scene {scene['art']}.")
            offset = scene["offset"] * SAMPLES_PER_FRAME + round(at * voices.SAMPLE_RATE)
            clip = effect_audio(effect["sound"])
            length = min(len(mixed) - offset, len(clip))
            mixed[offset:offset + length] += clip[:length]
    return mixed


def prepare_scenes(plan, parsed, args, work, encoder):
    import numpy as np

    from reel import make_narration, run_media, word_events

    scenes = []
    narrator = None
    external = None
    spoken = [entry[0] for entry in parsed]
    if (args.voice or args.speak is not None or args.silent) and any(
        scene.get("seconds", "auto") == "auto" for scene in plan["scenes"]
    ):
        raise ValueError("Give each scene a duration in seconds when using --silent, --voice or --speak.")
    if args.voice:
        track = work / "provided.wav"
        run_media([encoder, "-v", "error", "-i", str(Path(args.voice).resolve()), "-vn", "-t", "180",
                   "-ac", "1", "-ar", str(voices.SAMPLE_RATE), "-c:a", "pcm_s16le", str(track)])
        external = voices.read_audio(track)
    elif args.speak is not None:
        if not shutil.which("say"):
            raise ValueError("System narration requires the macOS say command.")
        track, spoken = make_narration(work, parsed, args.speak)
        external = voices.read_audio(track)
    elif not args.silent:
        narrator = voices.Narrator(
            args.kokoro or plan.get("voice", voices.DEFAULT_VOICE),
            args.speed if args.speed is not None else plan.get("speed", 1.04),
            plan.get("language"),
        )

    pieces = []
    offset = 0
    for index, (entry, parsed_scene) in enumerate(zip(plan["scenes"], parsed)):
        frames, title, line, _ = parsed_scene
        if narrator:
            samples, words = narrator.speak(line)
            required = math.ceil(len(samples) / SAMPLES_PER_FRAME)
            if entry.get("seconds", "auto") == "auto":
                frames = max(FPS, required + (10 if index == len(parsed) - 1 else 5))
            if frames < required:
                raise ValueError(f"Scene {index + 1} needs {required / FPS:.2f}s of speech. Use 'auto' or add time.")
        else:
            start = offset * SAMPLES_PER_FRAME
            end = start + frames * SAMPLES_PER_FRAME
            samples = external[start:end] if external is not None else np.zeros(0, dtype=np.float32)
            words = [{"start": a / FPS, "end": b / FPS, "text": word}
                     for a, b, word in word_events(line, spoken[index])]
        if offset + frames > 180 * FPS:
            raise ValueError("Spoken reel exceeds 180 seconds. Split it into shorter reels.")
        padded = np.pad(samples, (0, frames * SAMPLES_PER_FRAME - len(samples)))
        pieces.append(padded)
        default_art = "photo" if "image" in entry or "clip" in entry else "headline"
        scenes.append({
            "art": entry.get("art", default_art), "text": title, "data": entry.get("data", {}),
            "frames": frames, "offset": offset, "words": words, "levels": voices.envelope(padded, FPS),
            "transition": entry.get("transition", "pop"), "breaks": entry.get("breaks", []),
            "emphasis": entry.get("emphasis", []), "effects": entry.get("effects", []),
        })
        offset += frames
    audio = np.concatenate(pieces)
    if narrator:
        peak = float(np.max(np.abs(audio)))
        if peak > 0:
            audio *= min(1.6, 0.9 / peak)
    if not args.silent:
        voices.write_audio(work / "narration.wav", audio)
    if not args.silent or any(entry["effects"] for entry in scenes):
        mixed = mix_effects(audio, scenes)
        mixed /= max(1, np.abs(mixed).max() / 0.97)
        voices.write_audio(work / "mix.wav", mixed)
    return scenes


@contextmanager
def canvas_renderer(config, program):
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    code = "\n".join((ASSETS / file).read_text(encoding="utf-8")
                     for file in ("runtime.js", "art.js", "presenters.js"))
    if program:
        code += "\n" + program
    with sync_playwright() as playwright:
        try:
            flags = ["--disable-background-networking"]
            if os.environ.get("REEL_ECO") == "1":
                flags.extend(["--disable-gpu", "--renderer-process-limit=1", "--disable-dev-shm-usage"])
            browser = playwright.chromium.launch(chromium_sandbox=True, args=flags)
            context = browser.new_context(offline=True, service_workers="block")
            context.route("**/*", lambda route: route.abort())
            page = context.new_page()
            page.set_content(
                '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
                'worker-src blob:; script-src \'unsafe-inline\'; font-src data:; connect-src \'none\'">'
            )
            page.add_script_tag(path=str(ASSETS / "bridge.js"))
            page.evaluate("source => startRenderer(source)", code)
            page.evaluate("args => runRenderer({action:'init', args})", config)

            def frame(index, number, *, cover=False, png=False, media=None, change=False):
                params = [index, number, cover, "image/png" if png else "image/jpeg"]
                if change:
                    params.append(media)
                encoded = page.evaluate("args => runRenderer({action:'frame', args})", params)
                return base64.b64decode(encoded, validate=True)

            yield frame
            browser.close()
        except PlaywrightError as error:
            raise ValueError(f"Canvas renderer: {error}") from None


@contextmanager
def video_pipe(encoder, target, preview):
    errors = tempfile.TemporaryFile()
    eco = os.environ.get("REEL_ECO") == "1"
    threads = "1" if eco else "4"
    process = subprocess.Popen([
        encoder, "-hide_banner", "-loglevel", "error", "-threads", threads, "-filter_threads", threads,
        "-f", "image2pipe", "-framerate", str(FPS),
        "-vcodec", "mjpeg", "-i", "pipe:0", "-an", "-c:v", "libx264",
        "-vf", "scale=in_range=full:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p",
        "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-preset", "veryfast" if preview or eco else "fast", "-crf", "21" if preview else ("18" if eco else "16"),
        "-maxrate", "18M", "-bufsize", "36M", "-threads", threads, "-movflags", "+faststart", str(target),
    ], stdin=subprocess.PIPE, stderr=errors)
    try:
        try:
            with process.stdin as pipe:
                yield pipe
        except BrokenPipeError:
            pass
        if process.wait():
            errors.seek(0)
            raise ValueError(errors.read().decode(errors="replace") or "FFmpeg encoder stopped.")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        errors.close()


def clip_frames(encoder, path, frames, work):
    from reel import run_media

    directory = work / "clip"
    directory.mkdir()
    run_media([encoder, "-v", "error", "-stream_loop", "-1", "-i", str(path), "-an",
               "-vf", "fps=30,scale=1280:1440:force_original_aspect_ratio=decrease", "-frames:v", str(frames),
               "-q:v", "3", str(directory / "%06d.jpg")])
    return directory


def write_text_assets(output, plan, scenes):
    from reel import timestamp

    words, subs, script = [], [], [plan["title"]]
    for index, (entry, scene) in enumerate(zip(plan["scenes"], scenes), 1):
        offset = scene["offset"]
        line = entry.get("narration", entry["text"]).strip()
        script.append(line)
        end = offset + scene["frames"]
        subs.append(f"{index}\n{timestamp(offset)} --> {timestamp(end)}\n{line}\n")
        for cue in scene["words"]:
            a = offset + round(cue["start"] * FPS)
            b = min(end, max(a + 1, offset + round(cue["end"] * FPS)))
            if a >= b:
                continue
            words.append(f"{len(words) + 1}\n{timestamp(a)} --> {timestamp(b)}\n{cue['text']}\n")
    for name, data in (
        ("caption.txt", plan["caption"].strip()), ("script.txt", "\n\n".join(script)),
        ("words.srt", "\n".join(words)), ("subtitles.srt", "\n".join(subs)),
        ("timeline.json", json.dumps({"fps": FPS, "scenes": scenes}, ensure_ascii=False, indent=2)),
    ):
        (output / name).write_text(data + "\n", encoding="utf-8")


def write_storyboards(output, rows):
    """Three readable inspection frames per scene, with six scenes per page."""
    from PIL import Image, ImageDraw, ImageFont

    width, height, gap = 270, 480, 16
    font = ImageFont.truetype(str(ASSETS / "fonts" / "DM-Sans.ttf"), 17)
    for start in range(0, len(rows), 6):
        page = rows[start:start + 6]
        sheet = Image.new("RGB", (3 * width + 4 * gap, gap + len(page) * (height + 2 * gap + 22)), "#171b24")
        draw = ImageDraw.Draw(sheet)
        for row, frames in enumerate(page):
            for col, (frame, thumbnail) in enumerate(frames):
                x = gap + col * (width + gap)
                y = gap + row * (height + 2 * gap + 22)
                draw.text((x, y), f"Scene {start + row + 1:02d}  /  {frame / FPS:.2f}s", font=font, fill="#ffffff")
                sheet.paste(thumbnail, (x, y + 25))
        sheet.save(output / f"storyboard-{start // 6 + 1:02d}.jpg", quality=90)


def render_motion(args, plan, base, parsed):
    from reel import ffmpeg_path, run_media

    encoder = ffmpeg_path()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    try:
        with tempfile.TemporaryDirectory(prefix=".frames-", dir=output) as directory:
            work = Path(directory)
            program = (base / plan["program"]).read_text(encoding="utf-8") if plan.get("program") else ""
            presenter = args.presenter if args.presenter is not None else plan.get("presenter")
            portrait = None
            if presenter and presenter not in PRESENTERS:
                path = Path(presenter) if args.presenter else base / presenter
                portrait = photo_bytes(path)
                presenter = "portrait"
            scenes = prepare_scenes(plan, parsed, args, work, encoder)
            config = {
                "fps": FPS, "width": 540 if args.preview else int(os.environ.get("REEL_WIDTH", "1080")),
                "fonts": font_assets(args.font),
                "title": plan["title"], "byline": plan.get("byline", ""), "presenter": presenter,
                "portrait": portrait, "style": args.style or plan.get("style", "paper"),
                "colors": plan.get("colors", {}), "captions": plan.get("captions", True), "scenes": scenes,
            }
            segments = output / "scenes" if args.keep_scenes else work / "scenes"
            segments.mkdir()
            review = []
            with canvas_renderer(config, program) as draw:
                for index, scene in enumerate(scenes):
                    print(f"Rendering {index + 1}/{len(scenes)} · {scene['art']} · {scene['frames']} frames",
                          flush=True)
                    source = plan["scenes"][index]
                    photo = photo_bytes(base / source["image"]) if "image" in source else None
                    clip = clip_frames(encoder, base / source["clip"], scene["frames"], work) if "clip" in source else None
                    poster = min(scene["frames"] - 1, round(scene["frames"] * 0.69))
                    last = scene["frames"] - 1
                    samples = [round(last * fraction) for fraction in (.13, .50, .85)] if args.preview else []
                    captured = {}
                    if index == 0:
                        cover_photo = encode((clip / f"{poster + 1:06}.jpg").read_bytes()) if clip else photo
                        (output / "cover.png").write_bytes(draw(0, poster, cover=True, png=True, media=cover_photo, change=True))
                    target = segments / f"scene-{index}.mp4"
                    with video_pipe(encoder, target, args.preview) as pipe:
                        for frame in range(scene["frames"]):
                            if clip:
                                photo = encode((clip / f"{frame + 1:06}.jpg").read_bytes())
                            data = draw(index, frame, media=photo, change=frame == 0 or clip is not None)
                            pipe.write(data)
                            if frame in samples:
                                from PIL import Image
                                with Image.open(io.BytesIO(data)) as still:
                                    captured[frame] = still.resize((270, 480), Image.Resampling.LANCZOS)
                            if args.keep_scenes and frame == poster:
                                (segments / f"frame-{index}.jpg").write_bytes(data)
                    if clip:
                        shutil.rmtree(clip)
                    if samples:
                        review.append([(frame, captured[frame]) for frame in samples])
            if review:
                write_storyboards(output, review)
            manifest = segments / "concat.txt"
            manifest.write_text("".join(f"file 'scene-{i}.mp4'\n" for i in range(len(scenes))), encoding="ascii")
            command = [encoder, "-v", "error", "-f", "concat", "-safe", "1", "-i", str(manifest)]
            if (work / "mix.wav").exists():
                command += ["-i", str(work / "mix.wav"), "-map", "0:v:0", "-map", "1:a:0",
                            "-c:a", "aac", "-ar", "48000", "-b:a", "128k"]
            run_media(command + ["-c:v", "copy", "-movflags", "+faststart", str(output / "reel.mp4")])
            if (work / "narration.wav").exists():
                (work / "narration.wav").replace(output / "narration.wav")
            write_text_assets(output, plan, scenes)
            if program:
                (output / "program.js").write_text(program, encoding="utf-8")
            saved = dict(plan)
            for key, value in (("voice", args.kokoro), ("speed", args.speed), ("style", args.style)):
                if value is not None:
                    saved[key] = value
            if args.presenter:
                saved["presenter"] = args.presenter if args.presenter in PRESENTERS else str(Path(args.presenter).resolve())
            if program:
                saved["program"] = "program.js"
            saved["scenes"] = [dict(entry) for entry in plan["scenes"]]
            for scene in saved["scenes"]:
                for key in ("image", "clip"):
                    if key in scene:
                        scene[key] = str((base / scene[key]).resolve())
            if saved.get("presenter") and saved["presenter"] not in PRESENTERS:
                saved["presenter"] = str((base / saved["presenter"]).resolve())
            (output / "plan.json").write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except BaseException:
        shutil.rmtree(output)
        raise
    print(output / "reel.mp4")

