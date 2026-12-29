"""Build a portable, inspectable OpenBot local skill. Registration belongs to OpenBot."""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def package(destination, instagram=False):
    destination = Path(destination).expanduser().resolve()
    folder = destination / ("ig-reel" if instagram else "reel-workbench")
    if folder.exists():
        raise ValueError(f"Skill already exists at {folder}. Choose a fresh destination for a new revision.")
    shutil.copytree(ROOT / "openbot/reel-workbench", folder,
                    ignore=shutil.ignore_patterns("__pycache__", ".DS_Store", "*.pyc"))
    refs = folder / "references"
    (refs / "examples").mkdir(parents=True)
    (refs / "motion").mkdir()
    (folder / "assets").mkdir()
    shutil.copy2(ROOT / "assets/mark.png", folder / "assets/icon.png")
    for name in ("MOTION.md", "VISUALS.md"):
        shutil.copy2(ROOT / name, refs)
    for name in ("code-to-reel.json", "bounce.js", "head-start.json", "head-start.js", "ice-test.json", "ice-test.js"):
        shutil.copy2(ROOT / "examples" / name, refs / "examples")
    for name in ("art.js", "runtime.js"):
        shutil.copy2(ROOT / "motion" / name, refs / "motion")
    if instagram:
        source = ROOT / "skills/ig-reel"
        workflow = (folder / "SKILL.md").read_text(encoding="utf-8")
        for path in ("MOTION.md", "VISUALS.md", "examples/head-start.json", "examples/ice-test.json"):
            workflow = workflow.replace(f"(references/{path})", f"({path})")
        (refs / "render-workflow.md").write_text(workflow, encoding="utf-8")
        for item in source.iterdir():
            if item.is_file() and item.name != "SKILL.md":
                shutil.copy2(item, folder / item.name)
        for name in ("ig-caption", "ig-human", "ig-audit"):
            shutil.copytree(ROOT / "skills" / name, refs / name, ignore=shutil.ignore_patterns("__pycache__"))
        skill = (source / "SKILL.md").read_text(encoding="utf-8")
        skill = skill.replace("<!-- runtime -->", (
            "Read [the rendering workflow](references/render-workflow.md) before rendering. "
            "Use its local runner at `scripts/run.py`. The writing helpers for "
            "[captions](references/ig-caption), [editorial review](references/ig-human) "
            "and [performance audits](references/ig-audit) are bundled under references."
        )).replace("Use the sibling `ig-human` and `ig-caption` tools", "Use the bundled editorial and caption tools")
        (folder / "SKILL.md").write_text(skill, encoding="utf-8")
    print(f"OpenBot local skill prepared at {folder}")
    print("Ask your OpenBot agent to register that folder with create_skill, or revise_skill for an existing skill.")
    return folder


def commands(sub):
    parser = sub.add_parser("openbot", help="Prepare the local skill in your OpenBot agent workspace.")
    parser.add_argument("destination", nargs="?", default="skills-to-import")
    parser.add_argument("--ig-reel", action="store_true", help="Bundle the combined Instagram and rendering skill.")
    parser.set_defaults(handler=lambda args: package(args.destination, args.ig_reel))

