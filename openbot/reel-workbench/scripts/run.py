"""Resolve the installed runtime without executing a user-supplied shell command."""
import json
import os
import subprocess
import sys
from pathlib import Path


def main():
    if os.name == "nt":
        home = Path(os.environ["LOCALAPPDATA"]) / "ReelWorkbench"
    else:
        home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "reel-workbench"
    home = Path(os.environ.get("REEL_HOME", home)).expanduser()
    manifest = home / "runtime.json"
    if not manifest.is_file():
        sys.exit("Install Reel Workbench on this bot's host. Set REEL_HOME for a custom prefix.")
    runtime = json.loads(manifest.read_text(encoding="utf-8"))
    command = sys.argv[1:]
    if not command or command[0] not in {"status", "voice", "render", "validate", "batch", "benchmark"}:
        sys.exit("Use status, voice, validate, render, batch or benchmark.")
    if os.name == "nt" or sys.platform == "linux":
        command.insert(0, "server")
    sys.exit(subprocess.call([runtime["python"], runtime["entry"], *command]))


if __name__ == "__main__":
    main()

