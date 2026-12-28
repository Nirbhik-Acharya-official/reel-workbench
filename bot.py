"""Build a portable, inspectable OpenBot local skill. Registration belongs to OpenBot."""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def package(destination):
    destination = Path(destination).expanduser().resolve()
    folder = destination / "reel-workbench"
    if folder.exists():
        raise ValueError(f"Skill already exists at {folder}. Choose a fresh destination for a new revision.")
    shutil.copytree(ROOT / "openbot/reel-workbench", folder,
                    ignore=shutil.ignore_patterns("__pycache__", ".DS_Store", "*.pyc"))
    refs = folder / "references"
    (refs / "examples").mkdir(parents=True)
    (refs / "motion").mkdir()
    (folder / "assets").mkdir()
    shutil.copy2(ROOT / "assets/mark.png", folder / "assets/icon.png")
    shutil.copy2(ROOT / "MOTION.md", refs)
    for name in ("code-to-reel.json", "bounce.js", "head-start.json", "head-start.js"):
        shutil.copy2(ROOT / "examples" / name, refs / "examples")
    for name in ("art.js", "runtime.js"):
        shutil.copy2(ROOT / "motion" / name, refs / "motion")
    print(f"OpenBot local skill prepared at {folder}")
    print("Ask your OpenBot agent to register that folder with create_skill, or revise_skill for an existing skill.")
    return folder


def commands(sub):
    parser = sub.add_parser("openbot", help="Prepare the local skill in your OpenBot agent workspace.")
    parser.add_argument("destination", nargs="?", default="skills-to-import")
    parser.set_defaults(handler=lambda args: package(args.destination))

