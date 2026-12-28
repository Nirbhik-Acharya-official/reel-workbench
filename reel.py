"""Validate and render a vertical reel from a portable JSON plan."""

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import wave
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

import animation
import bot
import server
import voices

FPS = 30
WIDTH, HEIGHT = 1080, 1920
PALETTES = (
    ("#172c28", "#c4eb92", "#f5f5e9"),
    ("#2d2445", "#d7bcff", "#fcf6ff"),
    ("#482b25", "#ffbb91", "#fff4df"),
    ("#142f49", "#9fe0ec", "#f2f8fb"),
)
STYLES = dict(zip(("botanical", "violet", "clay", "midnight"), PALETTES))


def required_text(value, label, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{label} must contain 1–{limit} characters.")
    return value.strip()


def read_plan(source):
    if source == "-":
        raw, base = sys.stdin.read(), Path.cwd()
    else:
        path = Path(source).resolve()
        raw, base = path.read_text(encoding="utf-8-sig"), path.parent

    plan = json.loads(raw)
    if not isinstance(plan, dict):
        raise ValueError("The plan must be a JSON object.")
    return plan, base


def load_plan(source):
    return parse_plan(*read_plan(source))


def parse_plan(plan, base):
    if plan.get("renderer", "motion") not in ("motion", "cards"):
        raise ValueError("Use the motion or cards renderer.")
    title = required_text(plan.get("title"), "title", 120)
    caption = required_text(plan.get("caption"), "caption", 2200)
    entries = plan.get("scenes")
    if not isinstance(entries, list) or not 1 <= len(entries) <= 30:
        raise ValueError("scenes must contain 1–30 scene objects.")

    scenes = []
    for index, entry in enumerate(entries, 1):
        label = f"Scene {index}"
        if not isinstance(entry, dict):
            raise ValueError(f"{label} must be an object.")
        seconds = entry.get("seconds", "auto")
        if seconds == "auto":
            seconds = 1  # Neural narration replaces this estimate before rendering.
        if type(seconds) not in (int, float):
            raise ValueError(f"{label} seconds must be a number.")
        try:
            duration = Decimal(str(seconds))
            if not duration.is_finite() or not 1 <= duration <= 20:
                raise ValueError(f"{label} seconds must be between 1 and 20.")
            frames = int((duration * FPS).to_integral_value(rounding=ROUND_HALF_UP))
        except InvalidOperation as error:
            raise ValueError(f"{label} seconds is invalid.") from error

        headline = required_text(entry.get("text"), f"{label} text", 140)
        narration = required_text(
            entry.get("narration", headline), f"{label} narration", 350
        )
        image = None
        if "image" in entry:
            image = base / required_text(entry["image"], f"{label} image", 1024)
            if not image.is_file():
                raise ValueError(f"{label} image does not exist: {image}")
        scenes.append((frames, headline, narration, image))

    if sum(scene[0] for scene in scenes) > 180 * FPS:
        raise ValueError("The reel must be 180 seconds or shorter.")
    animation.validate_motion(plan, base)
    return title, caption, scenes


def ffmpeg_path():
    executable = os.environ.get("REEL_FFMPEG") or shutil.which("ffmpeg")
    if executable:
        return executable
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError) as error:
        raise ValueError("Install requirements.txt or set REEL_FFMPEG.") from error


def run_media(command, cwd=None):
    result = subprocess.run(command, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode:
        message = result.stderr.decode(errors="replace").strip()
        raise ValueError(message or f"{command[0]} exited with code {result.returncode}.")


def draw_card(path, headline, index, photo, font_path, style=None, presenter=None):
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    background, accent, foreground = STYLES[style] if style else PALETTES[index % len(PALETTES)]
    canvas = Image.new("RGB", (WIDTH, HEIGHT), background)
    if photo:
        with Image.open(photo) as image:
            photo_crop = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (900, 610))
            canvas.paste(photo_crop, (90, 220))
    draw = ImageDraw.Draw(canvas)
    top = 1020 if photo else 665
    draw.rounded_rectangle((94, top - 62, 218, top - 52), radius=5, fill=accent)
    if not photo:
        draw.arc((690, 265, 1015, 590), 25, 308, fill=accent, width=5)
        draw.ellipse((835, 408, 870, 443), fill=accent)

    for size in range(110, 29, -4):
        font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size=size)
        lines, line = [], ""
        for word in headline.split():
            candidate = f"{line} {word}".strip()
            if line and draw.textlength(candidate, font=font) > 870:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
        if len(lines) * (size + 13) <= 540 and all(
            draw.textlength(line, font=font) <= 870 for line in lines
        ):
            break
    else:
        raise ValueError("A headline is too wide. Use shorter words or supply a different font.")

    for offset, line in enumerate(lines):
        draw.text((94, top + offset * (size + 13)), line, font=font, fill=foreground)
    if presenter:
        x, y, size = 93, 1510, 170
        if presenter == "cartoon":
            draw.ellipse((x, y, x + size, y + size), fill=accent)
            for eye in (x + 57, x + 113):
                draw.ellipse((eye - 7, y + 62, eye + 7, y + 78), fill=background)
            draw.arc((x + 55, y + 76, x + 115, y + 116), 15, 165, fill=background, width=5)
        else:
            with Image.open(presenter) as portrait:
                cropped = ImageOps.fit(ImageOps.exif_transpose(portrait).convert("RGB"), (size, size))
                mask = Image.new("L", (size, size))
                ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
                canvas.paste(cropped, (x, y), mask)
    canvas.save(path)


def timestamp(frame):
    milliseconds = (frame * 1000 + FPS // 2) // FPS
    seconds, milliseconds = divmod(milliseconds, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def make_narration(work, scenes, voice):
    sample_rate = 24000
    track = work / "narration.wav"
    speaking_frames = []
    with wave.open(str(track), "wb") as output:
        output.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
        for index, (frames, _, words, _) in enumerate(scenes, 1):
            phrase = work / f"phrase-{index}.wav"
            script = work / "phrase.txt"
            script.write_text(words, encoding="utf-8")
            command = [
                "say", "--file-format=WAVE", "--data-format=LEI16@24000",
                "-o", str(phrase), "-f", str(script),
            ]
            if voice:
                command += ["-v", voice]
            run_media(command)
            with wave.open(str(phrase), "rb") as audio:
                if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, sample_rate):
                    raise ValueError("The system voice returned an unsupported audio format.")
                samples = frames * sample_rate // FPS
                if audio.getnframes() > samples:
                    raise ValueError(f"Scene {index} needs more time for its narration.")
                speaking_frames.append(max(1, round(audio.getnframes() * FPS / sample_rate)))
                output.writeframes(audio.readframes(audio.getnframes()))
                output.writeframes(b"\0" * (2 * (samples - audio.getnframes())))
    return track, speaking_frames


def word_events(words, frames):
    tokens = words.split()
    count = min(len(tokens), frames)
    for index in range(count):
        start = index * frames // count
        end = (index + 1) * frames // count
        first = index * len(tokens) // count
        last = (index + 1) * len(tokens) // count
        yield start, end, " ".join(tokens[first:last])


def write_ass(path, events):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Words,Arial,70,&H00FFFFFF,&H00FFFFFF,&H00212121,&H00212121,-1,0,0,0,100,100,0,0,3,14,0,2,120,130,290,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def ass_time(frame):
        return timestamp(frame)[1:-1].replace(",", ".")

    lines = [header]
    for start, end, words in events:
        safe = words.replace("\\", "／").replace("{", "｛").replace("}", "｝")
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Words,,0,0,0,,{safe}\n")
    path.write_text("".join(lines), encoding="utf-8")


def render(args):
    plan, base = read_plan(args.plan)
    title, caption, scenes = parse_plan(plan, base)
    use_motion = plan.get("renderer") == "motion" or "program" in plan or any(
        "art" in entry or "clip" in entry or entry.get("seconds", "auto") == "auto"
        for entry in plan["scenes"]
    )
    if use_motion or args.motion or args.kokoro or args.preview:
        return animation.render_motion(args, plan, base, scenes)
    if args.style and args.style not in STYLES:
        raise ValueError("Use --motion for this animation style.")
    encoder = ffmpeg_path()
    output = Path(args.output).resolve()
    narration = Path(args.voice).resolve() if args.voice else None
    if narration and not narration.is_file():
        raise ValueError(f"Voice track does not exist: {narration}")
    if args.speak is not None and not shutil.which("say"):
        raise ValueError("System narration requires macOS say. Supply an audio file with --voice.")
    if args.presenter and args.presenter != "cartoon" and not Path(args.presenter).is_file():
        raise ValueError("Presenter must be 'cartoon' or an image file.")
    output.mkdir(parents=True, exist_ok=False)

    try:
        with tempfile.TemporaryDirectory(prefix=".render-", dir=output) as temp_dir:
            work = Path(temp_dir)
            speaking_frames = [scene[0] for scene in scenes]
            if args.speak is not None:
                narration, speaking_frames = make_narration(work, scenes, args.speak)
            draw_card(work / "cover.png", title, 0, scenes[0][3], args.font, args.style, args.presenter)
            segments, subtitles, timed_words, cursor = [], [], [], 0
            for index, (frames, headline, voice_line, photo) in enumerate(scenes):
                still = work / f"card-{index}.png"
                segment = f"scene-{index}.mp4"
                draw_card(still, headline, index, photo, args.font, args.style, args.presenter)
                motion = (
                    "scale=2160:3840,"
                    "zoompan=z='1+0.00035*on':x='iw/2-iw/zoom/2':"
                    f"y='ih/2-ih/zoom/2':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS}"
                )
                if args.word_captions:
                    events = list(word_events(voice_line, speaking_frames[index]))
                    write_ass(work / "words.ass", events)
                    motion += ",ass=words.ass"
                    for start, end, word in events:
                        span = f"{timestamp(cursor + start)} --> {timestamp(cursor + end)}"
                        timed_words.append(f"{len(timed_words) + 1}\n{span}\n{word}\n")
                run_media([
                    encoder, "-hide_banner", "-loglevel", "error", "-i", str(still),
                    "-vf", motion, "-frames:v", str(frames), "-an", "-c:v", "libx264",
                    "-threads", "2", "-preset", "veryfast", "-crf", "20",
                    "-pix_fmt", "yuv420p", str(work / segment),
                ], cwd=work)
                segments.append(f"file '{segment}'")
                words = " ".join(voice_line.split())
                subtitles.append(
                    f"{index + 1}\n{timestamp(cursor)} --> {timestamp(cursor + frames)}\n{words}\n"
                )
                cursor += frames

            manifest = work / "segments.txt"
            manifest.write_text("\n".join(segments) + "\n", encoding="ascii")
            command = [encoder, "-hide_banner", "-loglevel", "error", "-f", "concat",
                       "-safe", "1", "-i", str(manifest)]
            if narration:
                duration = f"{cursor / FPS:.6f}"
                command += [
                    "-i", str(narration), "-map", "0:v:0", "-map", "1:a:0",
                    "-af", f"apad=whole_dur={duration}", "-c:a", "aac", "-t", duration,
                ]
            command += ["-c:v", "copy", "-movflags", "+faststart", str(work / "reel.mp4")]
            run_media(command)

            (work / "caption.txt").write_text(caption + "\n", encoding="utf-8")
            (work / "subtitles.srt").write_text("\n".join(subtitles), encoding="utf-8")
            (work / "script.txt").write_text(
                title + "\n\n" + "\n\n".join(scene[2] for scene in scenes) + "\n",
                encoding="utf-8",
            )
            for name in ("reel.mp4", "cover.png", "caption.txt", "subtitles.srt", "script.txt"):
                (work / name).replace(output / name)
            if args.word_captions:
                (output / "words.srt").write_text("\n".join(timed_words), encoding="utf-8")
            if args.keep_scenes:
                (output / "scenes").mkdir()
                for segment_index in range(len(scenes)):
                    for name in (f"card-{segment_index}.png", f"scene-{segment_index}.mp4"):
                        (work / name).replace(output / "scenes" / name)
                if args.speak is not None:
                    narration.replace(output / "narration.wav")
    except BaseException:
        shutil.rmtree(output)
        raise
    print(output / "reel.mp4")


def add_render_options(export):
    voice = export.add_mutually_exclusive_group()
    voice.add_argument("--voice", help="Optional audio file timed to the plan.")
    voice.add_argument("--speak", nargs="?", const="", metavar="VOICE",
                       help="Speak each scene with a macOS system voice.")
    voice.add_argument("--kokoro", nargs="?", const=voices.DEFAULT_VOICE, metavar="ID",
                       help="Use a local Kokoro voice, default af_heart.")
    voice.add_argument("--silent", action="store_true", help="Skip narration. Set seconds on each scene.")
    export.add_argument("--speed", type=float, help="Kokoro speech speed, between 0.5 and 2.")
    export.add_argument("--motion", action="store_true", help="Use the Canvas renderer for a legacy plan.")
    export.add_argument("--preview", action="store_true", help="Render a quick 540 × 960 motion preview.")
    export.add_argument("--font", help="Optional font file for on-screen text.")
    export.add_argument("--style", choices=animation.STYLES, help="Use a consistent palette.")
    export.add_argument("--presenter", help="Use a named presenter or a portrait image.")
    export.add_argument("--word-captions", action="store_true", help="Burn estimated word timings into the video.")
    export.add_argument("--keep-scenes", action="store_true", help="Keep source cards, clips, and generated voice.")


def check_install():
    from argparse import Namespace

    with tempfile.TemporaryDirectory(prefix="reel-check-") as directory:
        path = Path(directory)
        plan = {
            "title": "Reel Workbench", "caption": "Local renderer check",
            "renderer": "motion", "scenes": [{"text": "Ready.", "art": "network"}],
        }
        source = path / "check.json"
        source.write_text(json.dumps(plan), encoding="utf-8")
        output = path / "output"
        render(Namespace(
            plan=str(source), output=str(output), voice=None, speak=None, silent=False,
            motion=True, kokoro=None, speed=None, style=None, preview=True, font=None, presenter=None,
            keep_scenes=False, word_captions=False,
        ))
        run_media([ffmpeg_path(), "-v", "error", "-xerror", "-i", str(output / "reel.mp4"),
                   "-map", "0:a:0", "-map", "0:v:0", "-f", "null", "-"])
    print("Browser, local speech and H.264/AAC export verified.")


def main(argv=None, limited=False):
    parser = argparse.ArgumentParser(description=__doc__)
    if argv is None:
        argv = sys.argv[1:]
    if os.environ.pop("REEL_SERVER", None) == "1" and argv and argv[0] in {
        "benchmark", "batch", "render", "status", "studio", "voice", "validate"
    }:
        argv = ["server", *argv]
    if argv and argv[0] in ("server", "_limited"):
        try:
            if argv[0] == "server":
                argv = server.enter(argv[1:])
            else:
                server.verify_scope()
                argv = argv[1:]
            with server.exclusive():
                return main(argv, limited=True)
        except (ValueError, OSError, StopIteration) as error:
            parser.exit(1, f"Server could not start with the requested limits: {error}\n")
    sub = parser.add_subparsers(dest="action", required=True)
    server.commands(sub, limited)
    bot.commands(sub)
    status = sub.add_parser("status", help="Check renderer dependencies.")
    status.add_argument("--check", action="store_true", help="Render and decode a short offline test.")
    validate = sub.add_parser("validate", help="Check a plan without rendering.")
    validate.add_argument("plan", help="JSON path or - for standard input.")
    export = sub.add_parser("render", help="Export an MP4, cover, caption, and script.")
    export.add_argument("plan", help="JSON path or - for standard input.")
    export.add_argument("--output", required=True, help="New directory for the export.")
    add_render_options(export)
    voices.add_voice(sub)
    from studio import add_studio
    add_studio(sub)
    args = parser.parse_args(argv)
    try:
        if args.action == "status":
            from PIL import ImageFont
            ImageFont.load_default(size=32)
            run_media([ffmpeg_path(), "-version"])
            print("FFmpeg and image renderer ready.")
            print(f"Kokoro · {len(voices.available())} local voices" if voices.installed() else "Kokoro · run voice setup")
            print("Antigravity CLI · " + (shutil.which("agy") or "use the app or IDE"))
            if args.check:
                check_install()
        elif args.action == "validate":
            load_plan(args.plan)
            print("Plan is valid.")
        elif args.action == "render":
            render(args)
        else:
            args.handler(args)
    except (OSError, ValueError, ImportError, wave.Error, RuntimeError, sqlite3.Error) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
