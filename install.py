"""One-command install for Antigravity and standalone use. No administrator privileges required."""

import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
SKILL = Path("skills/reel-workbench/SKILL.md")
MODULES = ("reel.py", "studio.py", "instagram.py", "dashboard.py", "animation.py", "voices.py", "server.py", "bot.py")
DOCS = ("README.md", "LICENSE", "requirements.txt", "MOTION.md", "VISUALS.md")
MARK = "Reel Workbench managed launcher"
RUNTIME = "3.12"


def default_home():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "ReelWorkbench"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "reel-workbench"


def interpreter(folder):
    return folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(*args, **options):
    return subprocess.run([str(value) for value in args], check=True, **options)


def get_environment(prefix):
    requirements = SOURCE / "requirements.txt"
    fingerprint = hashlib.sha256(requirements.read_bytes()).hexdigest()[:12]
    env = prefix / "environments" / fingerprint
    python = interpreter(env)
    if not python.is_file():
        env.parent.mkdir(parents=True, exist_ok=True)
        if (3, 11) <= sys.version_info[:2] <= (3, 13):
            venv.EnvBuilder(with_pip=True).create(env)
        else:
            # Includes the Python bundled with macOS developer tools and newer
            # interpreters for which ONNX Runtime has no compatible wheel.
            with tempfile.TemporaryDirectory() as tools:
                uv = shutil.which("uv")
                if not uv:
                    venv.EnvBuilder(with_pip=True).create(tools)
                    bootstrap = interpreter(Path(tools))
                    run(bootstrap, "-m", "pip", "install", "uv>=0.8,<1")
                    uv = bootstrap.with_name("uv.exe" if os.name == "nt" else "uv")
                run(uv, "venv", "--python", RUNTIME, "--seed", "--allow-existing", env)
    run(python, "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", requirements)
    run(python, "-m", "playwright", "install", "chromium", "--only-shell")
    return python


def atomic_text(path, data, executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        temp.write(data)
    staged = Path(temp.name)
    if executable:
        staged.chmod(0o755)
    staged.replace(path)


def install(prefix, skills, bin_dir, server=False):
    prefix.mkdir(parents=True, exist_ok=True)
    python = get_environment(prefix)
    releases = prefix / "releases"
    releases.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="stage-", dir=releases) as staging:
        bundle = Path(staging)
        for name in MODULES + DOCS:
            shutil.copy2(SOURCE / name, bundle)
        for directory in ("motion", "examples", "web", "assets", "openbot", "skills"):
            shutil.copytree(SOURCE / directory, bundle / directory, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        fingerprint = hashlib.sha256()
        for item in sorted(bundle.rglob("*")):
            if item.is_file():
                fingerprint.update(item.relative_to(bundle).as_posix().encode())
                fingerprint.update(item.read_bytes())
        runtime = releases / fingerprint.hexdigest()[:16]
        run(python, bundle / "reel.py", "voice", "setup")
        run(python, bundle / "reel.py", *(["server"] if server else []), "status", "--check")
        if not runtime.exists():
            bundle.replace(runtime)

    entry = runtime / "reel.py"
    launcher = bin_dir / ("reel-workbench.cmd" if os.name == "nt" else "reel-workbench")
    if launcher.exists() and MARK not in launcher.read_text(encoding="utf-8", errors="replace"):
        launcher = prefix / "bin" / launcher.name
    if os.name == "nt":
        profile = "setlocal\nset REEL_SERVER=1\n" if server else ""
        body = f'@echo off\nrem {MARK}\n{profile}"{python}" "{entry}" %*\n'
        command = "& '" + str(launcher).replace("'", "''") + "'"
    else:
        profile = "export REEL_SERVER=1\n" if server else ""
        body = f'#!/bin/sh\n# {MARK}\n{profile}exec {shlex.quote(str(python))} {shlex.quote(str(entry))} "$@"\n'
        command = shlex.quote(str(launcher))
    atomic_text(launcher, body, executable=True)
    atomic_text(prefix / "runtime.json", json.dumps({"python": str(python), "entry": str(entry)}))
    if os.name == "nt":
        atomic_text(prefix / "python.cmd", f'@echo off\nrem {MARK}\n"{python}" %*\n')
    source_skill = (SOURCE / SKILL).read_text(encoding="utf-8")
    skill = source_skill.replace(
        "<!-- runtime -->",
        f"Run commands with \x60{command}\x60 using the user's working directory. "
        f"The bundled examples, MOTION.md and README.md are in \x60{runtime}\x60.",
    )
    destination = skills / "reel-workbench" / "SKILL.md"
    atomic_text(destination, skill)
    for folder in sorted((runtime / "skills").glob("ig-*")):
        for source in folder.iterdir():
            if not source.is_file():
                continue
            body = source.read_text(encoding="utf-8")
            if source.name == "SKILL.md":
                body = body.replace("<!-- runtime -->", (
                    f"Run Reel Workbench with `{command}`. "
                    f"The motion guide and examples are in `{runtime}`. "
                    "Use the interpreter from the runtime manifest if python3 is missing."
                ))
            atomic_text(skills / folder.name / source.name, body)
    print(f"\nInstalled Reel Workbench and Instagram skills in {destination.parent.parent}")
    print(f"Try {command} status")
    print("Open a fresh local Antigravity conversation and type /ig-reel or /reel-workbench")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path)
    parser.add_argument("--skills-dir", type=Path, default=Path.home() / ".gemini/config/skills")
    parser.add_argument("--bin-dir", type=Path)
    parser.add_argument("--server", action="store_true", default=os.environ.get("REEL_SERVER") == "1",
                        help="Apply the limited profile to every runtime command on Windows or systemd Linux.")
    args = parser.parse_args()
    if sys.version_info < (3, 9):
        parser.exit(1, "Run this installer with Python 3.9 or later.\n")
    prefix = (args.prefix or default_home()).expanduser().resolve()
    default_bin = prefix / "bin" if args.prefix or os.name == "nt" else Path.home() / ".local/bin"
    try:
        install(prefix, args.skills_dir.expanduser().resolve(), (args.bin_dir or default_bin).expanduser().resolve(),
                server=args.server)
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        parser.exit(1, f"Installation failed: {error}\n")


if __name__ == "__main__":
    main()
