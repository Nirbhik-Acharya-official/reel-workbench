"""Local speech, word alignment and audio envelopes for the animation clock."""

import hashlib
import json
import os
import re
import tempfile
import wave
from pathlib import Path
from urllib.request import urlopen

SAMPLE_RATE = 24000
DEFAULT_VOICE = "af_heart"
CACHE = Path(os.environ.get("REEL_CACHE", Path.home() / ".cache/reel-workbench")).expanduser()
MODEL_DIR = CACHE / "kokoro-v1.0"
RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
FILES = {
    "kokoro-v1.0.onnx": "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
LANGUAGES = {
    "a": "en-us", "b": "en-gb", "e": "es", "f": "fr-fr",
    "h": "hi", "i": "it", "p": "pt-br", "j": "ja", "z": "cmn",
}


def installed():
    return all((MODEL_DIR / name).is_file() for name in FILES)


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def setup():
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        path = MODEL_DIR / name
        if path.is_file() and checksum(path) == expected:
            continue
        print(f"Downloading {name} for offline speech…", flush=True)
        with tempfile.NamedTemporaryFile(dir=MODEL_DIR, delete=False) as out:
            temp = Path(out.name)
        try:
            with urlopen(f"{RELEASE}/{name}", timeout=90) as stream, temp.open("wb") as out:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    out.write(block)
            if checksum(temp) != expected:
                raise ValueError(f"Downloaded {name} did not match its release checksum. Run setup again.")
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    print("Kokoro model and voices verified.")


def load_voice():
    from kokoro_onnx import Kokoro

    if not installed():
        raise ValueError("Run 'voice setup' once to install the local Kokoro model.")
    model, voices = (str(MODEL_DIR / name) for name in FILES)
    if os.environ.get("REEL_ECO") == "1":
        import onnxruntime as ort
        settings = ort.SessionOptions()
        settings.intra_op_num_threads = settings.inter_op_num_threads = 1
        settings.enable_cpu_mem_arena = False
        settings.add_session_config_entry("session.intra_op.allow_spinning", "0")
        session = ort.InferenceSession(model, sess_options=settings, providers=["CPUExecutionProvider"])
        return Kokoro.from_session(session, voices)
    return Kokoro(model, voices)


def available():
    import numpy as np

    if not installed():
        raise ValueError("Run 'voice setup' before listing voices.")
    with np.load(MODEL_DIR / "voices-v1.0.bin", allow_pickle=False) as voices:
        return sorted(voices.files)


def phoneme_words(timings):
    groups = []
    start = end = None
    for item in timings:
        if item.phoneme.isspace():
            if start is not None:
                groups.append((start, end))
                start = None
        else:
            if start is None:
                start = item.start
            end = item.end
    if start is not None:
        groups.append((start, end))
    return groups


def word_cues(text, timings, model, language, duration):
    """Keep the written words, including numbers that expand to multiple spoken words."""
    words = text.split()
    spans = phoneme_words(timings)
    if not spans:
        raise ValueError("This voice model did not return phoneme timestamps.")
    boundaries = list(range(len(words) + 1))
    if len(words) != len(spans):
        # eSpeak can expand acronyms, dates and numbers, or contract two adjacent words.
        from difflib import SequenceMatcher
        # Align the actual phonemes to the words even when a boundary has no pause.
        parts = [model.tokenizer.phonemize(word, language).replace(" ", "") for word in words]
        target = "".join(parts)
        phones = [item for item in timings if not item.phoneme.isspace()]
        spoken = "".join(item.phoneme for item in phones)
        spans = [(item.start, item.end) for item in phones for _ in item.phoneme]
        anchors = [(0, 0)]
        for i, j, size in SequenceMatcher(None, target, spoken, autojunk=False).get_matching_blocks():
            if size:
                anchors.extend(((i, j), (i + size, j + size)))
        anchors.append((len(target), len(spoken)))
        boundaries = [0]
        position = 0
        for part in parts[:-1]:
            position += len(part)
            a, b = max(pair for pair in anchors if pair[0] <= position)
            c, d = min(pair for pair in anchors if pair[0] >= position)
            boundaries.append(round(b + (position - a) * (d - b) / max(c - a, 1)))
        boundaries.append(len(spans))
    cues = []
    for index, word in enumerate(words):
        first = boundaries[index]
        last = boundaries[index + 1]
        start = spans[min(first, len(spans) - 1)][0]
        end = max(start, spans[max(0, last - 1)][1])
        cues.append({"text": word, "start": round(start, 5), "end": round(min(end, duration), 5)})
    return cues


class Narrator:
    def __init__(self, voice=DEFAULT_VOICE, speed=1.04, language=None):
        if not isinstance(voice, str) or voice not in available():
            raise ValueError("Unknown Kokoro voice. Run 'voice list' for available names.")
        if type(speed) not in (float, int) or not 0.5 <= speed <= 2:
            raise ValueError("Speech speed must be between 0.5 and 2.")
        self.voice = voice
        self.speed = speed
        self.language = language or LANGUAGES[voice[0]]
        if not isinstance(self.language, str) or not re.fullmatch(r"[a-z]{2,3}(?:-[a-z]{2,4})?", self.language):
            raise ValueError("Use an eSpeak language code, for example en-us.")
        self.model = None

    def speak(self, text):
        import numpy as np

        key = json.dumps([3, self.voice, self.speed, self.language, text], ensure_ascii=False)
        cache = CACHE / "utterances" / (hashlib.sha256(key.encode()).hexdigest() + ".npz")
        if cache.is_file() and not os.environ.get("REEL_NO_CACHE"):
            try:
                with np.load(cache, allow_pickle=False) as saved:
                    return saved["samples"], json.loads(str(saved["words"]))
            except (OSError, ValueError, KeyError):
                cache.unlink(missing_ok=True)
        if self.model is None:
            self.model = load_voice()
        samples, rate, timings = self.model.create_timed(
            text, voice=self.voice, speed=self.speed, lang=self.language,
            sentence_pause=0.13, clause_pause=0.055,
        )
        if rate != SAMPLE_RATE or not len(samples) or not np.isfinite(samples).all():
            raise ValueError("Kokoro did not produce valid 24 kHz speech.")
        samples = samples.astype(np.float32)
        words = word_cues(text, timings, self.model, self.language, len(samples) / rate)
        if os.environ.get("REEL_NO_CACHE"):
            return samples, words
        cache.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=cache.parent, delete=False) as handle:
            temp = Path(handle.name)
            np.savez(handle, samples=samples, words=json.dumps(words))
        temp.replace(cache)
        return samples, words


def write_audio(path, samples):
    import numpy as np

    pcm = (np.clip(samples, -1, 1) * 32767).round().astype("<i2")
    with wave.open(str(path), "wb") as track:
        track.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        track.writeframes(pcm.tobytes())


def read_audio(path):
    import numpy as np

    with wave.open(str(path), "rb") as track:
        if (track.getnchannels(), track.getsampwidth(), track.getframerate()) != (1, 2, SAMPLE_RATE):
            raise ValueError("Expected a mono 24 kHz PCM wave file.")
        return np.frombuffer(track.readframes(track.getnframes()), dtype="<i2").astype(np.float32) / 32768


def envelope(samples, fps):
    import numpy as np

    block = SAMPLE_RATE // fps
    audio = np.pad(samples, (0, -len(samples) % block)).reshape(-1, block)
    rms = np.sqrt(np.mean(audio ** 2, axis=1))
    level = np.clip(rms / max(0.035, float(np.percentile(rms, 94))), 0, 1)
    return np.round(level, 3).tolist()


def voice_command(args):
    if args.voice_action == "setup":
        setup()
    elif args.voice_action == "list":
        for name in available():
            print(f"{name:16} {LANGUAGES.get(name[0], '')}")
    else:
        output = Path(args.output)
        if output.exists():
            raise ValueError(f"File already exists: {output}")
        samples, _ = Narrator(args.name, args.speed, args.language).speak(args.text)
        output.parent.mkdir(parents=True, exist_ok=True)
        write_audio(output, samples)
        print(f"{output} · {len(samples) / SAMPLE_RATE:.2f}s")


def add_voice(sub):
    command = sub.add_parser("voice", help="Set up, list or audition local neural voices.")
    tasks = command.add_subparsers(dest="voice_action", required=True)
    command.set_defaults(handler=voice_command)
    tasks.add_parser("setup", help="Download and verify Kokoro weights and voices.")
    tasks.add_parser("list", help="List available voice IDs and languages.")
    sample = tasks.add_parser("sample", help="Render a local voice audition to WAV.")
    sample.add_argument("name", nargs="?", default=DEFAULT_VOICE)
    sample.add_argument("--text", default="Start with one small idea. Now, watch it move.")
    sample.add_argument("--output", default="voice.wav")
    sample.add_argument("--speed", type=float, default=1.04)
    sample.add_argument("--language")

