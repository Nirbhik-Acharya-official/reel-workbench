"""Local production library, script approvals, publishing and reporting."""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import time
from argparse import Namespace
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from uuid import uuid4

import animation
import instagram as ig


def root_for(args):
    return Path(args.project).expanduser().resolve() / ".reel-workbench"


def show(value):
    print(json.dumps(value, indent=2, ensure_ascii=False))


def identifier(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", value):
        raise ValueError("Use 1–64 ASCII letters, numbers, hyphens or underscores for an ID.")
    return value


def media_id(value):
    if not re.fullmatch(r"[0-9]+", value):
        raise ValueError("Instagram IDs must contain digits only.")
    return value


def read_object(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    return data


def library(db):
    result = {}
    for row in db.execute("SELECT * FROM library ORDER BY kind,name"):
        result.setdefault(row["kind"], {})[row["name"]] = json.loads(row["data"])
    result["jobs"] = [dict(row) for row in db.execute(
        "SELECT id,reel,account,due,state,media,error FROM jobs ORDER BY due,id"
    )]
    result["insights"] = [
        {**json.loads(row["data"]), "observed": row["observed"], "account": row["account"]}
        for row in db.execute("SELECT * FROM metrics ORDER BY observed DESC")
    ]
    return result


def save_idea(db, name, subject, brand=None):
    from reel import required_text
    if brand:
        ig.get_record(db, "brand", brand)
    data = {"text": required_text(subject, "Idea", 8000), "brand": brand, "created": ig.utc_now()}
    with db:
        ig.put_record(db, "idea", identifier(name), data)


def save_media(db, root, name, source):
    from reel import ffmpeg_path, run_media

    identifier(name)
    extension = source.suffix.lower()
    if extension not in (".mp4", ".mov", ".webm", ".jpg", ".jpeg", ".png", ".webp"):
        raise ValueError("Use a JPEG, PNG, WebP, MP4, MOV or WebM file.")
    is_clip = extension in (".mp4", ".mov", ".webm")
    if is_clip:
        run_media([ffmpeg_path(), "-v", "error", "-protocol_whitelist", "file,pipe",
                   "-i", str(source), "-map", "0:v:0", "-frames:v", "1", "-f", "null", "-"])
    else:
        from PIL import Image
        with Image.open(source) as image:
            image.verify()
    folder = root / "media"
    folder.mkdir(exist_ok=True)
    path = folder / (uuid4().hex + extension)
    try:
        shutil.copy2(source, path)
        with db:
            ig.put_record(db, "media", name, {
                "file": str(path), "type": "clip" if is_clip else "image", "created": ig.utc_now(),
            })
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def store_draft(db, root, name, plan, brand=None, when=None, test=None):
    from reel import load_plan

    folder = root / "drafts"
    folder.mkdir(exist_ok=True)
    path = folder / f"{identifier(name)}-{uuid4().hex[:12]}.json"
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        title, _, _ = load_plan(str(path))
        with db:
            ig.put_record(db, "draft", name, {
                "file": str(path), "title": title, "brand": brand, "when": when,
                "test": test, "approved": None,
            })
    except BaseException:
        path.unlink()
        raise
    print(path)


def add_draft(args, db, root):
    path = Path(args.plan).resolve()
    plan = read_object(path)
    from reel import load_plan
    load_plan(str(path))
    for scene in plan["scenes"]:
        for key in ("image", "clip"):
            if key in scene:
                scene[key] = str((path.parent / scene[key]).resolve())
    if "program" in plan:
        program = path.parent / plan["program"]
        destination = root / "drafts" / f"art-{uuid4().hex[:12]}.js"
        destination.parent.mkdir(exist_ok=True)
        shutil.copy2(program, destination)
        plan["program"] = str(destination)
    if plan.get("presenter") and plan["presenter"] not in animation.PRESENTERS:
        plan["presenter"] = str((path.parent / plan["presenter"]).resolve())
    if args.brand:
        ig.get_record(db, "brand", args.brand)
    when = ig.date_with_zone(args.when) if args.when else None
    store_draft(db, root, args.name, plan, args.brand, when)


def demo(args, db, root):
    name = identifier(args.name)
    if db.execute("SELECT 1 FROM library WHERE kind='draft' AND name=?", (name,)).fetchone():
        raise ValueError("This demo ID is in use. Provide another --name.")
    args.plan = Path(__file__).parent / "examples/code-to-reel.json"
    args.brand = args.when = None
    add_draft(args, db, root)
    approve(args, db, root)
    build(args, db, root)


def variants(args, db, root):
    draft = ig.get_record(db, "draft", args.name)
    if not 2 <= len(args.hook) <= 3 or len(set(args.hook)) != len(args.hook):
        raise ValueError("Provide two or three different --hook values.")
    plan = read_object(draft["file"])
    from reel import required_text
    for hook in args.hook:
        required_text(hook, "hook", 140)
    names = [identifier(f"{args.name}-hook-{index}") for index in range(1, len(args.hook) + 1)]
    if any(db.execute("SELECT 1 FROM library WHERE kind='draft' AND name=?", (name,)).fetchone() for name in names):
        raise ValueError("Hook drafts already exist. Use a new base draft name.")
    for name, hook in zip(names, args.hook):
        plan["scenes"][0].update(text=hook, narration=hook)
        for key in ("breaks", "emphasis", "effects"):
            plan["scenes"][0].pop(key, None)
        store_draft(db, root, name, plan, draft.get("brand"), draft.get("when"), args.name)


def version(contents, program):
    digest = hashlib.sha256(contents)
    if program is not None:
        digest.update(b"\x00")
        digest.update(program)
    return digest.hexdigest()


def draft_sources(path):
    contents = path.read_bytes()
    plan = json.loads(contents)
    program = (path.parent / plan["program"]).read_bytes() if "program" in plan else None
    return contents, plan, program


def approve(args, db, root):
    from reel import load_plan

    with db:
        db.execute("BEGIN IMMEDIATE")
        draft = ig.get_record(db, "draft", args.name)
        path = Path(draft["file"])
        contents, _, program = draft_sources(path)
        load_plan(str(path))
        draft["approved"] = version(contents, program)
        if getattr(args, "expected", None) and args.expected != draft["approved"]:
            raise ValueError("The draft changed after you opened it. Refresh and review the latest script.")
        ig.put_record(db, "draft", args.name, draft)
    print(f"Approved {args.name}.")


def build(args, db, root):
    from reel import render

    draft = ig.get_record(db, "draft", args.name)
    source = Path(draft["file"])
    contents, plan, program = draft_sources(source)
    if draft["approved"] != version(contents, program):
        raise ValueError("Approve this version of the script before rendering.")
    if draft["brand"]:
        brand = ig.get_record(db, "brand", draft["brand"])
    else:
        brand = {}
    output = root / "exports" / f"{identifier(args.name)}-{uuid4().hex[:12]}"
    for key in ("voice", "style", "colors", "presenter", "speed", "byline", "language"):
        if key in brand:
            plan.setdefault(key, brand[key])
    plan.setdefault("renderer", "motion")
    with tempfile.TemporaryDirectory(dir=source.parent) as directory:
        snapshot = Path(directory) / "plan.json"
        if program is not None:
            (snapshot.parent / "program.js").write_bytes(program)
            plan["program"] = "program.js"
        snapshot.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        options = Namespace(**vars(args))
        options.plan = str(snapshot)
        options.output = str(output)
        options.keep_scenes = True
        render(options)
        if not (output / "plan.json").exists():
            shutil.copy2(snapshot, output / "plan.json")
    with db:
        ig.put_record(db, "export", args.name, {
            "path": str(output), "title": draft["title"], "test": draft.get("test"),
            "brand": draft["brand"], "created": ig.utc_now(),
        })


def brand(args, db, root):
    from reel import required_text
    data = read_object(args.profile)
    required_text(data.get("name"), "brand name", 150)
    animation.validate_motion({**data, "scenes": []}, Path(args.profile).parent)
    if data.get("presenter") and data["presenter"] not in animation.PRESENTERS:
        path = (Path(args.profile).resolve().parent / data["presenter"]).resolve()
        if not path.is_file():
            raise ValueError("Brand presenter image does not exist.")
        data["presenter"] = str(path)
    with db:
        ig.put_record(db, "brand", identifier(args.name), data)


def reference(args, db, root):
    data = read_object(args.metadata)
    if data.get("url"):
        ig.https_url(data["url"])
    if args.transcribe and not data.get("video"):
        raise ValueError("Add a local video path to transcribe its spoken audio.")
    for key in ("video", "transcript_file"):
        if data.get(key):
            source = (Path(args.metadata).resolve().parent / data[key]).resolve()
            if not source.is_file():
                raise ValueError(f"Reference {key} does not exist.")
            target = root / "references" / f"{uuid4().hex}{source.suffix}"
            target.parent.mkdir(exist_ok=True)
            shutil.copy2(source, target)
            data[key] = str(target)
    if args.transcribe:
        whisper = shutil.which("whisper")
        if not whisper or not shutil.which("ffmpeg"):
            raise ValueError("Transcription requires the optional Whisper and FFmpeg command-line tools.")
        with tempfile.TemporaryDirectory() as work:
            subprocess.run([whisper, data["video"], "--model", args.whisper_model, "--output_dir", work,
                            "--task", "transcribe", "--output_format", "txt"], check=True)
            path = Path(work) / (Path(data["video"]).stem + ".txt")
            data["transcript"] = path.read_text(encoding="utf-8").strip()
    with db:
        ig.put_record(db, "reference", identifier(args.name), data)


def discover(args, db, root):
    if not 1 <= args.limit <= 50:
        raise ValueError("Use a discovery limit between 1 and 50 posts.")
    api = ig.Instagram(args.token_env, args.api_version, facebook_login=True)
    items = ig.discover(api, media_id(args.account_id), args.username, args.limit)
    if args.save:
        with db:
            for item in items:
                ig.put_record(db, "reference", "instagram-" + media_id(str(item["id"])), {
                    "title": (item.get("caption") or f"@{args.username}")[:120],
                    "url": item.get("permalink"), "creator": args.username, **item,
                })
    show(items)


def account(args, db, root):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", args.token_env):
        raise ValueError("Supply an environment variable name for the access token.")
    api = ig.Instagram(args.token_env, args.api_version)
    response = api.request("me", {"fields": "user_id,username"})
    account_id = media_id(str(response.get("user_id") or response.get("id", "")))
    with db:
        existing = db.execute("SELECT name,data FROM library WHERE kind='account'").fetchall()
        for row in existing:
            recorded = json.loads(row["data"])
            if row["name"] == args.name and recorded["id"] != account_id:
                raise ValueError("This account name already refers to another Instagram profile.")
            if row["name"] != args.name and recorded["id"] == account_id:
                raise ValueError(f"This Instagram profile is already connected as {row['name']}.")
        ig.put_record(db, "account", identifier(args.name), {
            "id": account_id, "username": response.get("username"),
            "token_env": args.token_env, "version": args.api_version,
        })
    print(f"Connected @{response.get('username', account_id)}.")


def hosted_assets(bucket, prefix, export, due):
    """Upload assets through the user's AWS CLI and issue temporary fetch URLs."""
    if not shutil.which("aws"):
        raise ValueError("The AWS CLI is required for --s3-bucket.")
    remaining = (datetime.fromisoformat(due) - datetime.now(timezone.utc)).total_seconds()
    if remaining > 5 * 86400:
        raise ValueError("Use a durable HTTPS URL for releases scheduled more than five days ahead.")
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket):
        raise ValueError("Invalid S3 bucket name.")
    key = uuid4().hex
    urls = []
    for name in ("reel.mp4", "cover.png"):
        source = Path(export["path"]) / name
        destination = f"s3://{bucket}/{prefix.strip('/')}/{key}/{name}"
        subprocess.run(["aws", "s3", "cp", str(source), destination, "--only-show-errors"], check=True)
        result = subprocess.run(
            ["aws", "s3", "presign", destination, "--expires-in", "604800"],
            check=True, capture_output=True, text=True,
        )
        urls.append(ig.https_url(result.stdout.strip()))
    return urls


def schedule(args, db, root):
    export = ig.get_record(db, "export", args.name)
    ig.get_record(db, "account", args.account)
    due = ig.utc_now() if args.when == "now" else ig.date_with_zone(args.when)
    if due < ig.utc_now() and args.when != "now":
        raise ValueError("Schedule a future time or specify now.")
    caption = (Path(export["path"]) / "caption.txt").read_text(encoding="utf-8").rstrip()
    video_url, cover_url = args.video_url, args.cover_url
    if args.s3_bucket:
        if cover_url:
            raise ValueError("--s3-bucket already generates a cover URL.")
        video_url, cover_url = hosted_assets(args.s3_bucket, args.s3_prefix, export, due)
    body = {"video_url": ig.https_url(video_url), "caption": caption, "media_type": "REELS"}
    if cover_url:
        body["cover_url"] = ig.https_url(cover_url)
    if args.trial:
        body["trial_params"] = {"graduation_strategy": args.trial}
    if args.ai_label:
        body["is_ai_generated"] = True
    with db:
        cursor = db.execute(
            "INSERT INTO jobs(reel,account,due,wake,data) VALUES(?,?,?,?,?)",
            (args.name, args.account, due, due, json.dumps(body)),
        )
    print(f"Queued Instagram job {cursor.lastrowid} for {due}.")


def manage_job(args, db, root):
    with db:
        if args.studio_action == "cancel":
            result = db.execute(
                "UPDATE jobs SET state='cancelled' WHERE id=? AND state IN ('queued','processing','failed')",
                (args.job,),
            )
        elif args.studio_action == "retry":
            result = db.execute(
                "UPDATE jobs SET state='queued',container=NULL,wake=?,error=NULL WHERE id=? AND state='failed'",
                (ig.utc_now(), args.job),
            )
        else:
            result = db.execute(
                "UPDATE jobs SET state='published',media=?,error=NULL WHERE id=? AND state IN ('review','claimed')",
                (media_id(args.media), args.job),
            )
        if not result.rowcount:
            raise ValueError("The job does not exist or is in a state that cannot take this action.")


def worker(args, db, root):
    if args.once:
        while ig.handle_due(db):
            pass
        return
    print("Instagram publishing worker is running.", flush=True)
    while True:
        if not ig.handle_due(db):
            time.sleep(5)


def insights(args, db, root):
    if not 1 <= args.limit <= 100:
        raise ValueError("Use an insights limit between 1 and 100 reels.")
    count = ig.refresh_insights(db, args.account, args.limit)
    print(f"Updated insights on {count} reel(s).")


def report(db, account=None):
    data = library(db)
    jobs = {(row["account"], row["media"]): row["reel"] for row in data["jobs"] if row["media"]}
    rows = []
    for item in data["insights"]:
        if account and item["account"] != account:
            continue
        stats = item["metrics"]
        views = stats.get("views")
        saves = stats.get("saved")
        shares = stats.get("shares")
        name = jobs.get((item["account"], item["id"]))
        row = {
            "account": item["account"], "reel": name, "media": item["id"],
            "hook_test": data.get("export", {}).get(name, {}).get("test"),
            "caption": item.get("caption"), "published": item.get("timestamp"),
            "permalink": item.get("permalink"), **stats,
        }
        if views and saves is not None and shares is not None:
            row["saves_and_shares_per_1000_views"] = round((saves + shares) * 1000 / views, 2)
        rows.append(row)
    for owner in {row["account"] for row in rows}:
        owned = [row for row in rows if row["account"] == owner and row.get("views") is not None]
        if not owned:
            continue
        typical = median(row["views"] for row in owned)
        for row in owned:
            row["sample_size"] = len(owned)
            if typical:
                row["times_median_views"] = round(row["views"] / typical, 2)
    return sorted(rows, key=lambda row: row.get("views") or 0, reverse=True)


def dm_rule(args, db, root):
    from reel import required_text
    ig.get_record(db, "account", args.account)
    media = media_id(args.media)
    with db:
        if args.remove:
            db.execute("DELETE FROM replies WHERE account=? AND media=?", (args.account, media))
        else:
            message = required_text(args.message, "private reply message", 500)
            db.execute("INSERT OR REPLACE INTO replies VALUES(?,?,?,?)",
                       (args.account, media, message, args.keyword))


def serve(args, db, root):
    from dashboard import run_server
    run_server(root / "studio.sqlite3", args.port, webhook=args.studio_action == "webhook",
               publish=getattr(args, "worker", False), launch=getattr(args, "open", False))


def handle(args):
    root = root_for(args)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with closing(ig.connect(root / "studio.sqlite3")) as db:
            args.operation(args, db, root)
    except subprocess.CalledProcessError as error:
        raise ValueError(f"{Path(error.cmd[0]).name} exited with code {error.returncode}.") from None
    except KeyboardInterrupt:
        return


def add_studio(sub):
    from reel import add_render_options

    studio = sub.add_parser("studio", help="Manage brand briefs, drafts, publishing, and insights.")
    studio.add_argument("--project", default=".", help="Project with the local Studio library.")
    tasks = studio.add_subparsers(dest="studio_action", required=True)

    def command(name, help_text, handler):
        parser = tasks.add_parser(name, help=help_text)
        parser.set_defaults(handler=handle, operation=handler)
        return parser

    command("library", "Show the local production calendar, exports, and insights.",
            lambda args, db, root: show(library(db)))
    parser = command("demo", "Render the included code-driven reel into this project's library.", demo)
    parser.add_argument("--name", default="code-to-reel")
    add_render_options(parser)
    parser = command("idea", "Save or revise an idea for a future script.",
                     lambda args, db, root: save_idea(db, args.name, args.text, args.brand))
    parser.add_argument("name")
    parser.add_argument("text")
    parser.add_argument("--brand")
    parser = command("media", "Import a photo or a video clip for reuse.",
                     lambda args, db, root: print(save_media(db, root, args.name, Path(args.path).resolve())))
    parser.add_argument("name")
    parser.add_argument("path")
    for name, label, action in (
        ("brand", "Save a brand profile from JSON.", brand),
        ("reference", "Save a reference from JSON.", reference),
    ):
        parser = command(name, label, action)
        parser.add_argument("name")
        parser.add_argument("profile" if name == "brand" else "metadata")
        if name == "reference":
            parser.add_argument("--transcribe", action="store_true")
            parser.add_argument("--whisper-model", default="base")
    parser = command("discover", "Rank a public professional account's recent reels by likes and comments.", discover)
    parser.add_argument("username")
    parser.add_argument("--account-id", required=True)
    parser.add_argument("--token-env", default="IG_FACEBOOK_ACCESS_TOKEN")
    parser.add_argument("--api-version", default="v27.0")
    quota = command("quota", "Read live Instagram publishing capacity.",
                    lambda args, db, root: show(ig.publishing_quota(*ig.client_for(db, args.account))))
    quota.add_argument("account")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--save", action="store_true")
    parser = command("draft", "Save a script draft and optional calendar date.", add_draft)
    parser.add_argument("name")
    parser.add_argument("plan")
    parser.add_argument("--brand")
    parser.add_argument("--when")
    parser = command("approve", "Approve the exact draft currently on disk.", approve)
    parser.add_argument("name")
    parser = command("variants", "Draft two or three alternate opens.", variants)
    parser.add_argument("name")
    parser.add_argument("--hook", action="append", required=True)
    parser = command("build", "Render an approved draft and save the source clips.", build)
    parser.add_argument("name")
    add_render_options(parser)

    parser = command("connect", "Verify an Instagram token and register an account.", account)
    parser.add_argument("name")
    parser.add_argument("--token-env", default="IG_ACCESS_TOKEN")
    parser.add_argument("--api-version", default="v27.0")
    parser = command("schedule", "Authorize an Instagram reel to be published at a specified time.", schedule)
    parser.add_argument("name")
    parser.add_argument("account")
    parser.add_argument("--when", required=True, help="ISO datetime with offset or now.")
    hosting = parser.add_mutually_exclusive_group(required=True)
    hosting.add_argument("--video-url")
    hosting.add_argument("--s3-bucket")
    parser.add_argument("--s3-prefix", default="reel-workbench")
    parser.add_argument("--cover-url")
    parser.add_argument("--trial", choices=("MANUAL", "SS_PERFORMANCE"))
    parser.add_argument("--ai-label", action="store_true")
    for name, label in (
        ("cancel", "Cancel an unclaimed scheduled post."),
        ("retry", "Retry a failed job before publishing."),
        ("record-published", "Record the confirmed Instagram ID after an uncertain result."),
    ):
        parser = command(name, label, manage_job)
        parser.add_argument("job", type=int)
        if name == "record-published":
            parser.add_argument("media")
    parser = command("worker", "Run the Instagram scheduling worker.", worker)
    parser.add_argument("--once", action="store_true")
    parser = command("insights", "Refresh the latest Instagram reel metrics.", insights)
    parser.add_argument("account")
    parser.add_argument("--limit", type=int, default=10)
    parser = command("report", "Compare cached views, saves, shares and hook variants by account.",
                     lambda args, db, root: show(report(db, args.account)))
    parser.add_argument("account", nargs="?")
    parser = command("dm-rule", "Configure a private comment reply for one Instagram post.", dm_rule)
    parser.add_argument("account")
    parser.add_argument("media")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--message")
    action.add_argument("--remove", action="store_true")
    parser.add_argument("--keyword")
    command("replies", "Show private-reply delivery status.",
            lambda args, db, root: show([dict(row) for row in db.execute("SELECT * FROM reply_events")]))
    for name, label, port in (
        ("dashboard", "Serve a loopback production dashboard.", 8765),
        ("webhook", "Serve a loopback Meta webhook behind your HTTPS proxy.", 8766),
    ):
        parser = command(name, label, serve)
        parser.add_argument("--port", type=int, default=port)
        if name == "dashboard":
            parser.add_argument("--worker", action="store_true", help="Also process due Instagram jobs.")
            parser.add_argument("--open", action="store_true", help="Open the dashboard in the default browser.")
