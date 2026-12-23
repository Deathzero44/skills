"""Read-only, dependency-free sample of public X timelines. Python 3.10+."""
import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import html
from http.client import HTTPException
import json
import re
import sys
import time
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request
import xml.etree.ElementTree as ET

SAMPLES = {
    "ai": ["OpenAI", "AnthropicAI", "GoogleDeepMind", "huggingface"],
    "dev": ["github", "vercel", "CloudflareDev", "Docker"],
    "product": ["ProductHunt", "figma", "framer", "Canva"],
}
HANDLE = re.compile(r"[a-zA-Z0-9_]{1,15}")
STATUS = re.compile(r"https://(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/([0-9]{1,22})/?")
CAP = 2 * 1024 * 1024
UTC = timezone.utc


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Limited(Exception):
    pass


def request_body(url):
    request = Request(url, headers={"User-Agent": "X-Intelligence/1", "Accept-Encoding": "identity"})
    with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=12) as response:
        if response.status == 204:
            return None
        if response.status != 200:
            raise ValueError
        body = response.read(CAP + 1)
    if len(body) > CAP:
        raise ValueError
    return body.decode("utf-8-sig")


def get(url):
    for attempt in range(2):
        try:
            return request_body(url)
        except HTTPError as exc:
            exc.close()
            if exc.code == 429:
                raise Limited from None
            if attempt or exc.code not in (500, 502, 503, 504):
                raise
        except (TimeoutError, HTTPException):
            if attempt:
                raise
        time.sleep(2)


def stamp(value):
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            raise ValueError
        return int(dt.timestamp())
    if type(value) not in (int, float):
        raise ValueError
    return int(value)


def api(handle, since):
    body = get(f"https://api.fxtwitter.com/2/profile/{handle}/statuses?count=100&since={since}")
    if body is None:
        return []
    doc = json.loads(body)
    if not isinstance(doc, dict) or doc.get("code", 200) != 200 or not isinstance(doc.get("results"), list):
        raise ValueError
    rows = []
    for group in doc["results"][:100]:
        if not isinstance(group, dict):
            continue
        items = group.get("statuses") if group.get("type") == "thread" else [group]
        if not isinstance(items, list):
            continue
        for item in items[:50]:
            if not isinstance(item, dict) or item.get("type") == "tombstone":
                continue
            author = item.get("author")
            if not isinstance(author, dict) or author.get("protected"):
                continue
            rows.append((author.get("screen_name"), str(item.get("id")),
                         item.get("created_timestamp") or item.get("created_at"), item.get("text")))
    if doc["results"] and not rows:
        raise ValueError
    return rows


def rss(handle, since):
    body = get(f"https://fxtwitter.com/{handle}/feed.xml")
    if not body or "<!DOCTYPE" in body or "<!ENTITY" in body or "\x00" in body:
        raise ValueError
    channel = ET.fromstring(body).find("channel")
    if channel is None:
        raise ValueError
    rows = []
    items = channel.findall("item")
    for item in items[:100]:
        link = (item.findtext("link") or "").partition("?")[0].partition("#")[0]
        match = STATUS.fullmatch(link)
        if match:
            text = (item.findtext("description") or item.findtext("title") or "")[:12000]
            text = re.sub(r"(?is)<blockquote\b[^>]*>.*?</blockquote>", " ", text)
            rows.append((*match.groups(), item.findtext("pubDate"), html.unescape(re.sub("<[^>]*>", " ", text))))
    if items and not rows:
        raise ValueError
    return rows


def normalize(rows, since, now):
    posts = {}
    valid = False
    for name, ident, created, text in rows:
        if not isinstance(name, str) or not HANDLE.fullmatch(name) or not re.fullmatch("[0-9]{1,22}", ident):
            continue
        if not isinstance(text, str) or not text.strip():
            continue
        try:
            ts = stamp(created)
            text = " ".join(text.split())[:1200]
            text.encode("utf-8")
        except (ValueError, OverflowError, TypeError, OSError, IndexError):
            continue
        if not 1142899200 <= ts <= now:
            continue
        valid = True
        if ts >= since:
            posts[ident] = dict(author=name, time=datetime.fromtimestamp(ts, UTC).isoformat(),
                                url=f"https://x.com/{name}/status/{ident}", text=text)
    if rows and not valid:
        raise ValueError
    return posts


def collect(handles, hours, per_source):
    now = int(time.time())
    since = now - hours * 3600
    seen, sources, posts = set(), [], []
    stopped = False
    for handle in handles:
        if not HANDLE.fullmatch(handle):
            raise ValueError("invalid handle")
        status = {"handle": handle, "status": "skipped" if stopped else "failed"}
        if sources and not stopped:
            time.sleep(1.5)
        sources.append(status)
        if stopped:
            continue
        for method in (api, rss):
            try:
                found = normalize(method(handle, since), since, now)
            except Limited:
                status.update(status="rate_limited")
                stopped = True
                break
            except HTTPError as exc:
                status[method.__name__ + "_error"] = f"HTTP {exc.code}"
                continue
            except (ValueError, OSError, HTTPException, ET.ParseError, RecursionError) as exc:
                status[method.__name__ + "_error"] = type(exc).__name__
                continue
            status.update(status="ok" if found else "no_new", via=method.__name__, observed=len(found))
            selected = 0
            for key in sorted(found, key=lambda k: found[k]["time"], reverse=True):
                if key not in seen:
                    seen.add(key)
                    posts.append(dict(source=handle, **found[key]))
                    selected += 1
                    if selected == per_source:
                        break
            status["included"] = selected
            break
    return {"from_utc": datetime.fromtimestamp(since, UTC).isoformat(),
            "to_utc": datetime.fromtimestamp(now, UTC).isoformat(),
            "sample_only": True, "sources": sources, "posts": posts}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--group", choices=list(SAMPLES) + ["all"], default="all")
    group.add_argument("--handles", nargs="+")
    cli.add_argument("--hours", type=int, default=24)
    cli.add_argument("--per-source", type=int, default=3)
    cli.add_argument("--list", action="store_true", help="List sample sources offline")
    args = cli.parse_args()
    if args.list:
        print(json.dumps(SAMPLES))
        return 0
    handles = args.handles or (SAMPLES[args.group] if args.group != "all" else sum(SAMPLES.values(), []))
    unique = {}
    for raw in handles:
        handle = raw.removeprefix("@")
        if not HANDLE.fullmatch(handle):
            cli.error("Use account names only, without links.")
        unique.setdefault(handle.lower(), handle)
    if len(unique) > 30 or not 1 <= args.hours <= 168 or not 1 <= args.per_source <= 10:
        cli.error("At most 30 accounts, 1-168 hours, and 1-10 posts per source.")
    result = collect(unique.values(), args.hours, args.per_source)
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))
    return 0 if any(s["status"] in ("ok", "no_new") for s in result["sources"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
