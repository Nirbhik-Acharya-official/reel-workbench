"""Instagram Platform API and durable publishing queue."""

import json
import os
import re
import sqlite3
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

METRICS = ("views", "reach", "likes", "comments", "saved", "shares")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Instagram:
    def __init__(self, token_env, version, *, facebook_login=False):
        self.token = os.environ.get(token_env)
        if not self.token:
            raise ValueError(f"Set the {token_env} environment variable.")
        if not re.fullmatch(r"v\d+\.\d+", version):
            raise ValueError("Instagram API version must look like v27.0.")
        host = "graph.facebook.com" if facebook_login else "graph.instagram.com"
        self.base = f"https://{host}/{version}/"
        self.opener = build_opener(NoRedirect())

    def request(self, path, query=None, body=None):
        if not re.fullmatch(r"(?:me|[0-9]+)(?:/[a-z_]+)?", path):
            raise ValueError("Invalid Instagram API path.")
        url = self.base + path
        if query:
            url += "?" + urlencode(query)
        headers = {"Authorization": f"Bearer {self.token}"}
        payload = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            payload = json.dumps(body).encode()
        try:
            with self.opener.open(Request(url, data=payload, headers=headers), timeout=25) as reply:
                return json.load(reply)
        except HTTPError as error:
            try:
                detail = json.load(error).get("error", {})
                message = str(detail.get("message", "Request rejected.")).replace(self.token, "[redacted]")
                raise ValueError(f"Instagram HTTP {error.code}: {message}") from error
            except (TypeError, AttributeError, json.JSONDecodeError):
                raise ValueError(f"Instagram HTTP {error.code}.") from error
        except (URLError, TimeoutError):
            raise ValueError("Instagram did not respond.") from None


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def date_with_zone(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("Use an ISO date and time with a timezone offset.")
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def https_url(value):
    if not isinstance(value, str):
        raise ValueError("A URL must be text.")
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError("Use an HTTPS URL without embedded login credentials.")
    return value


def connect(path):
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS library (
            kind TEXT NOT NULL, name TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(kind,name)
        );
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY, reel TEXT NOT NULL, account TEXT NOT NULL,
            due TEXT NOT NULL, wake TEXT NOT NULL, data TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'queued', container TEXT, media TEXT, error TEXT
        );
        CREATE TABLE IF NOT EXISTS metrics (
            account TEXT NOT NULL, media TEXT NOT NULL, observed TEXT NOT NULL,
            data TEXT NOT NULL, PRIMARY KEY(account,media)
        );
        CREATE TABLE IF NOT EXISTS replies (
            account TEXT NOT NULL, media TEXT NOT NULL, message TEXT NOT NULL,
            keyword TEXT, PRIMARY KEY(account,media)
        );
        CREATE TABLE IF NOT EXISTS reply_events (
            account TEXT NOT NULL, comment TEXT NOT NULL, state TEXT NOT NULL,
            error TEXT, PRIMARY KEY(account,comment)
        );
    """)
    return db


def get_record(db, kind, name):
    row = db.execute("SELECT data FROM library WHERE kind=? AND name=?", (kind, name)).fetchone()
    if not row:
        raise ValueError(f"Unknown {kind}: {name}")
    return json.loads(row["data"])


def put_record(db, kind, name, data):
    db.execute(
        "INSERT OR REPLACE INTO library(kind,name,data) VALUES(?,?,?)",
        (kind, name, json.dumps(data, ensure_ascii=False)),
    )


def client_for(db, account):
    record = get_record(db, "account", account)
    api = Instagram(record["token_env"], record["version"])
    profile = api.request("me", {"fields": "user_id,username"})
    if str(profile.get("user_id") or profile.get("id")) != record["id"]:
        raise ValueError("The active token is for a different Instagram account. Verify the token variable.")
    return api, record["id"]


def publishing_quota(api, account_id):
    result = api.request(f"{account_id}/content_publishing_limit", {"fields": "quota_usage,config"})
    rows = result.get("data")
    if not rows:
        raise ValueError("Instagram did not return this account's publishing quota.")
    settings = rows[0].get("config") or rows[0].get("rate_limit_settings") or {}
    used = int(rows[0]["quota_usage"])
    total = int(settings["quota_total"])
    if used < 0 or total < 0:
        raise ValueError("Invalid Instagram publishing quota.")
    return {"used": used, "total": total, "remaining": max(0, total - used),
            "window_seconds": int(settings.get("quota_duration", 86400))}


def settle_job(db, job, *, state, container=None, media=None, error=None, wait=0):
    wake = datetime.fromtimestamp(time.time() + wait, timezone.utc).isoformat(timespec="seconds")
    with db:
        db.execute(
            "UPDATE jobs SET state=?, container=COALESCE(?, container), media=?, error=?, wake=? WHERE id=?",
            (state, container, media, error, wake, job["id"]),
        )


def handle_due(db):
    """Perform one network stage. Each write stage is claimed before the request."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        job = db.execute(
            "SELECT * FROM jobs WHERE state IN ('queued','processing') AND wake<=? ORDER BY wake,id LIMIT 1",
            (utc_now(),),
        ).fetchone()
        if not job:
            return False
        db.execute("UPDATE jobs SET state='claimed', error=NULL WHERE id=?", (job["id"],))

    phase = "setup"
    try:
        api, account_id = client_for(db, job["account"])
        if not publishing_quota(api, account_id)["remaining"]:
            # Do not create expiring media containers while this account is at capacity.
            settle_job(db, job, state=job["state"], wait=1800,
                       error="Instagram quota reached. Rechecking in 30 minutes.")
            with db:
                db.execute("UPDATE jobs SET wake=?, error=? WHERE account=? AND state='queued' AND wake<=?",
                           (datetime.fromtimestamp(time.time()+1800, timezone.utc).isoformat(timespec="seconds"),
                            "Waiting for account quota.", job["account"], utc_now()))
            return True
        if not job["container"]:
            phase = "create"
            container = api.request(f"{account_id}/media", body=json.loads(job["data"]))["id"]
            settle_job(db, job, state="processing", container=container, wait=60)
            return True

        phase = "status"
        status = api.request(job["container"], query={"fields": "status_code"})["status_code"]
        if status == "IN_PROGRESS":
            settle_job(db, job, state="processing", wait=60)
        elif status == "FINISHED":
            phase = "publish"
            result = api.request(f"{account_id}/media_publish", body={"creation_id": job["container"]})
            warning = "Instagram reported a configuration issue." if result.get("config_issue") else None
            settle_job(db, job, state="published", media=result["id"], error=warning)
        elif status == "PUBLISHED":
            settle_job(db, job, state="review", error="Instagram already published this container. Record its media ID.")
        else:
            settle_job(db, job, state="failed", error=f"Instagram container status: {status}.")
    except (ValueError, KeyError, OSError, TypeError, AttributeError, IndexError) as error:
        state = "review" if phase == "publish" else "failed"
        settle_job(db, job, state=state, error=str(error)[:350])
    return True


def refresh_insights(db, account, limit):
    api, account_id = client_for(db, account)
    query = {"fields": "id,caption,permalink,timestamp,media_product_type", "limit": min(limit, 50)}
    count = 0
    for _ in range(20):
        page = api.request(f"{account_id}/media", query)
        for item in page.get("data", []):
            if item.get("media_product_type") != "REELS":
                continue
            result = api.request(f"{item['id']}/insights", {"metric": ",".join(METRICS)})
            values = {}
            for metric in result.get("data", []):
                observations = metric.get("values", [])
                if observations:
                    values[metric["name"]] = observations[-1]["value"]
                elif "total_value" in metric:
                    values[metric["name"]] = metric["total_value"]["value"]
            with db:
                db.execute(
                    "INSERT OR REPLACE INTO metrics VALUES(?,?,?,?)",
                    (account, item["id"], utc_now(), json.dumps({**item, "metrics": values})),
                )
            count += 1
            if count >= limit:
                return count
        paging = page.get("paging", {})
        after = paging.get("cursors", {}).get("after")
        if not paging.get("next") or not after:
            break
        query["after"] = after
    return count


def discover(api, account_id, username, limit):
    if not re.fullmatch(r"[a-zA-Z0-9_.]{1,30}", username):
        raise ValueError("Enter an Instagram username without the @ prefix.")
    fields = (
        "business_discovery.username(" + username + "){username,"
        f"media.limit({limit})"
        "{id,caption,like_count,comments_count,permalink,timestamp,media_product_type}}"
    )
    response = api.request(account_id, {"fields": fields})
    posts = response["business_discovery"]["media"].get("data", [])
    reels = [item for item in posts if item.get("media_product_type") == "REELS"]
    return sorted(
        reels, key=lambda item: (item.get("like_count") or 0) + (item.get("comments_count") or 0),
        reverse=True,
    )


def ingest_comments(db, event):
    if event.get("object") != "instagram":
        return
    for entry in event.get("entry", []):
        account_id = str(entry.get("id", ""))
        accounts = db.execute("SELECT name,data FROM library WHERE kind='account'").fetchall()
        matches = [row["name"] for row in accounts if json.loads(row["data"])["id"] == account_id]
        if not matches:
            continue
        account = matches[0]
        for change in entry.get("changes", []):
            if change.get("field") != "comments":
                continue
            value = change.get("value", {})
            comment = str(value.get("id", ""))
            sender = str(value.get("from", {}).get("id", ""))
            media = str(value.get("media", {}).get("id", ""))
            if not re.fullmatch(r"[0-9]+", comment) or not sender or sender == account_id:
                continue
            rule = db.execute(
                "SELECT * FROM replies WHERE account=? AND media=?", (account, media)
            ).fetchone()
            if not rule:
                continue
            keyword = rule["keyword"]
            if keyword and keyword.casefold() not in str(value.get("text", "")).casefold():
                continue
            try:
                api, _ = client_for(db, account)
            except ValueError:
                continue
            with db:
                claim = db.execute(
                    "INSERT OR IGNORE INTO reply_events VALUES(?,?,'claimed',NULL)",
                    (account, comment),
                )
            if not claim.rowcount:
                continue
            try:
                api.request(f"{account_id}/messages", body={
                    "recipient": {"comment_id": comment}, "message": {"text": rule["message"]},
                })
            except (OSError, ValueError) as error:
                outcome, detail = "review", str(error)[:350]
            else:
                outcome, detail = "sent", None
            with db:
                db.execute(
                    "UPDATE reply_events SET state=?,error=? WHERE account=? AND comment=?",
                    (outcome, detail, account, comment),
                )
