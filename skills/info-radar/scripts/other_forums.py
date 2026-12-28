#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Multi-forum reader for the info-radar skill.

Read-only helper covering other software-sharing communities besides
小众软件论坛.  Sites:

  v2ex      V2EX (www.v2ex.com)        public JSON API, no login
  github    GitHub project search      api.github.com/search (60 req/h without token)
  hackernews Hacker News "Show HN"     hn.algolia.com public API
  producthunt Product Hunt new products Atom feed
  reddit    Reddit (via opencli browser)
  getfoss   GetFoss open-source directory
  chiphell  Chiphell (hardware/digital forum, archiver pages only)

The 小众软件论坛 reader lives in appinn_forum.py and is used for that site.
Everything here is GET only and prints UTF-8 JSON to stdout.
"""
import argparse
import datetime as dt
import html
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# V2EX nodes with a steady stream of software / project posts.
V2EX_NODES = {
    "create": "分享创造",
    "share": "分享发现",
    "software": "软件",
    "opensource": "开源软件",
    "starter": "创造者",
    "ai-tools": "AI Tools",
    "agent": "AI Agent",
    "tools": "工具",
    "programmer": "程序员",
    "deals": "优惠信息",
    "free": "免费赠送",
    "coupon-hunting": "薅羊毛",
    "freebie": "薅羊毛",
    "qna": "问与答",
}
# V2EX node aliases the user may say in Chinese.
V2EX_NODE_ALIASES = {
    "分享创造": "create", "分享发现": "share", "软件": "software",
    "开源软件": "opensource", "创造者": "starter", "程序员": "programmer",
    "优惠信息": "deals", "免费赠送": "free", "薅羊毛": "coupon-hunting",
    "问与答": "qna",
}


class FetchError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------
def _get(url, tries=2, timeout=30, accept=None):
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Accept": accept or "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
        })
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503) and attempt < tries - 1:
                wait = int(e.headers.get("Retry-After") or 0) or 10
                time.sleep(min(wait, 30))
                continue
            if e.code in (403, 429):
                raise FetchError(f"blocked ({e.code}) {url}")
            break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            time.sleep(1 + attempt * 2)
    raise FetchError(f"{url} -> {last}")


def get_json(url, **kw):
    body = _get(url, **kw)
    return json.loads(body)


# --------------------------------------------------------------------------
# Text helpers
# --------------------------------------------------------------------------
def html_to_text(cooked, max_len=None):
    """HTML -> readable plain text (same behaviour as appinn_forum.py)."""
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", cooked or "")
    s = re.sub(r"(?is)<div[^>]*class=[\"'][^\"']*lightbox-wrapper[^\"']*[\"'][^>]*>.*?</div>\s*(?:</div>)?", " ", s)
    s = re.sub(r"(?i)<img[^>]*>", " ", s)
    s = re.sub(r"(?is)<a\b[^>]*>(.*?)</a>", r"\1", s)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</?(?:p|div|li|ul|ol|h1|h2|h3|h4|blockquote|pre|table|tr)\b[^>]*>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\u00a0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    s = "\n".join(l.strip() for l in s.split("\n")).strip()
    if max_len and len(s) > max_len:
        s = s[:max_len].rstrip() + "…"
    return s


def _iso_ts(ts):
    if not ts:
        return None
    try:
        return dt.datetime.fromtimestamp(int(ts), dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except (TypeError, ValueError, OSError):
        return str(ts)


def _iso_iso(s):
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(
            dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return s


def extract_links_html(cooked, limit=8):
    """Product-ish hrefs from a block of HTML (github/gitee first)."""
    seen = []
    for m in re.finditer(r"(?is)<a\b[^>]*?\bhref\s*=\s*\"([^\"]+)\"", cooked or ""):
        u = html.unescape(m.group(1)).strip()
        if u.startswith("//"):
            u = "https:" + u
        if not u.lower().startswith(("http://", "https://")):
            continue
        host = urllib.parse.urlparse(u).netloc.lower()
        if any(h in host for h in ("h2cdn.appinn.me", "v2ex.com", "cdn.v2ex.com",
                                   "google-analytics", "doubleclick")):
            continue
        if u not in seen:
            seen.append(u)
    code = [u for u in seen if any(h in u for h in ("github.com", "gitee.com", "gitlab.com", "codeberg.org"))]
    rest = [u for u in seen if u not in code]
    return (code + rest)[:limit]


def extract_links_plain(text, limit=8):
    """Bare URLs in a plain-text body (V2EX topic content etc.)."""
    urls = re.findall(r"https?://[^\s<>\"'）)】\]]+", text or "")
    seen = []
    for u in urls:
        u = u.rstrip(".,;:!?")
        if u not in seen:
            seen.append(u)
    code = [u for u in seen if any(h in u for h in ("github.com", "gitee.com", "gitlab.com", "codeberg.org"))]
    rest = [u for u in seen if u not in code]
    return (code + rest)[:limit]


# --------------------------------------------------------------------------
# V2EX
# --------------------------------------------------------------------------
def _v2ex_node(name):
    if not name:
        return None
    name = V2EX_NODE_ALIASES.get(name, name)
    return name


def _v2ex_brief(t):
    node = t.get("node") or {}
    member = t.get("member") or {}
    content = t.get("content") or ""
    return {
        "id": t.get("id"),
        "title": t.get("title"),
        "url": t.get("url") or f"https://www.v2ex.com/t/{t.get('id')}",
        "node": node.get("name"),
        "node_title": V2EX_NODES.get(node.get("name"), node.get("title") or node.get("name")),
        "author": member.get("username"),
        "created": _iso_ts(t.get("created")),
        "last_active": _iso_ts(t.get("last_modified") or t.get("last_touched")),
        "replies": t.get("replies"),
        "excerpt": html_to_text(content, 200),
        "links": extract_links_plain(content, 4),
    }


def _v2ex_pages(url, pages, limit):
    out = []
    for p in range(1, pages + 1):
        data = get_json(url + (f"&p={p}" if "?" in url else f"?p={p}"))
        if not isinstance(data, list) or not data:
            break
        out.extend(data)
        if len(out) >= limit:
            break
        time.sleep(0.5)
    return out[:limit]


def cmd_v2ex_list(args):
    node = _v2ex_node(args.node)
    order = args.order or "latest"
    limit = args.limit or 20
    if node:
        url = f"https://www.v2ex.com/api/topics/show.json?node_name={urllib.parse.quote(node)}"
        topics = _v2ex_pages(url, args.page or 1, limit)
        label = f"V2EX / {V2EX_NODES.get(node, node)}"
    elif order == "hot":
        topics = get_json("https://www.v2ex.com/api/topics/hot.json")[:limit]
        label = "V2EX / 热门话题"
    else:
        topics = get_json("https://www.v2ex.com/api/topics/latest.json")[:limit]
        label = "V2EX / 最新话题"
    briefs = [_v2ex_brief(t) for t in topics]
    if args.keyword:
        kw = args.keyword.lower()
        briefs = [b for b in briefs
                  if kw in (b["title"] or "").lower() or kw in (b["excerpt"] or "").lower()]
    if args.since_days:
        cut = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=args.since_days)
        keep = []
        for b in briefs:
            try:
                d = dt.datetime.strptime(b["created"], "%Y-%m-%d %H:%M UTC").replace(tzinfo=dt.timezone.utc)
                if d >= cut:
                    keep.append(b)
            except (TypeError, ValueError):
                keep.append(b)
        briefs = keep
    return {"source": label, "node": node,
            "query": {"order": order, "node": node, "keyword": args.keyword},
            "total_returned": len(briefs), "topics": briefs}


def cmd_v2ex_topic(args):
    data = get_json(f"https://www.v2ex.com/api/topics/show.json?id={args.id}")
    if not data:
        raise FetchError(f"topic {args.id} not found")
    t = data[0]
    content = t.get("content") or ""
    out = _v2ex_brief(t)
    out["content"] = content
    out["links"] = extract_links_plain(content, 10)
    if args.replies:
        try:
            reps = get_json(f"https://www.v2ex.com/api/replies/show.json?topic_id={args.id}") or []
        except FetchError:
            reps = []
        out["reply_list"] = [{
            "author": (r.get("member") or {}).get("username"),
            "created": _iso_ts(r.get("created")),
            "text": html_to_text(r.get("content") or "", 300),
        } for r in reps[:args.replies]]
        out["replies_note"] = f"前 {len(out['reply_list'])} 条，共 {t.get('replies')} 条回复"
    return out


def cmd_v2ex_nodes(args):
    nodes = get_json("https://www.v2ex.com/api/nodes/all.json")
    out = []
    for n in nodes:
        name = n.get("name")
        if name in V2EX_NODES or any(k in (n.get("title") or "") for k in ("分享", "软件", "工具", "开源", "创造", "AI")):
            out.append({"name": name, "title": n.get("title"), "topics": n.get("topics"),
                        "header": (n.get("header") or "")[:120]})
    out.sort(key=lambda x: -(x.get("topics") or 0))
    return {"site": "v2ex", "nodes": out[:args.limit]}


# --------------------------------------------------------------------------
# GitHub
# --------------------------------------------------------------------------
def _gh_brief(repo):
    return {
        "full_name": repo.get("full_name"),
        "name": repo.get("name"),
        "url": repo.get("html_url"),
        "description": (repo.get("description") or "").strip(),
        "stars": repo.get("stargazers_count"),
        "forks": repo.get("forks_count"),
        "language": repo.get("language"),
        "topics": repo.get("topics") or [],
        "created": _iso_iso(repo.get("created_at")),
        "updated": _iso_iso(repo.get("pushed_at")),
        "homepage": repo.get("homepage") or None,
        "archived": bool(repo.get("archived")),
    }


def cmd_github(args):
    q = args.query
    if args.topic:
        q = f"topic:{args.topic} " + (q or "")
    if args.stars:
        q += f" stars:>={args.stars}"
    if args.language:
        q += f" language:{args.language}"
    q = q.strip() or "topic:windows"
    url = ("https://api.github.com/search/repositories?q=" + urllib.parse.quote(q)
           + f"&sort={args.sort}&order=desc&per_page={min(args.limit or 15, 30)}")
    data = get_json(url)
    items = data.get("items") or []
    return {
        "source": f"GitHub 搜索：{q}",
        "query": {"q": q, "sort": args.sort, "total": data.get("total_count")},
        "total_returned": len(items),
        "projects": [_gh_brief(r) for r in items],
    }


# --------------------------------------------------------------------------
# Hacker News (Show HN)
# --------------------------------------------------------------------------
def _hn_brief(h):
    title = h.get("title") or ""
    is_show = title.lower().startswith("show hn")
    url = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
    return {
        "id": h.get("objectID"),
        "title": title,
        "url": url,
        "hn_url": f"https://news.ycombinator.com/item?id={h.get('objectID')}",
        "points": h.get("points"),
        "comments": h.get("num_comments"),
        "author": h.get("author"),
        "created": _iso_iso(h.get("created_at")),
        "show_hn": is_show,
    }


def cmd_hackernews(args):
    q = args.query or ""
    tags = "show_hn" if args.show_hn else "story"
    params = {"tags": tags, "hitsPerPage": min(args.limit or 20, 50)}
    if q:
        params["query"] = q
        endpoint = "search"
    else:
        endpoint = "search_by_date"
    url = "https://hn.algolia.com/api/v1/" + endpoint + "?" + urllib.parse.urlencode(params)
    data = get_json(url)
    hits = data.get("hits") or []
    briefs = [_hn_brief(h) for h in hits]
    if args.min_points is not None:
        briefs = [b for b in briefs if (b.get("points") or 0) >= args.min_points]
    return {"source": "Hacker News / Show HN", "query": {"q": q, "show_hn": tags == "show_hn"},
            "total_returned": len(briefs), "projects": briefs}


# --------------------------------------------------------------------------
# Product Hunt (Atom feed)
# --------------------------------------------------------------------------
def _ph_entries():
    import xml.etree.ElementTree as ET
    root = ET.fromstring(_get("https://www.producthunt.com/feed",
                              accept="application/atom+xml, application/xml, text/xml, */*"))
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in root.findall("a:entry", ns):
        title = (e.findtext("a:title", default="", namespaces=ns) or "").strip()
        link_el = e.find("a:link", ns)
        url = link_el.get("href") if link_el is not None else ""
        content = e.findtext("a:content", default="", namespaces=ns) or ""
        tag_m = re.search(r"(?is)<p[^>]*>(.*?)</p>", content)
        tagline = html_to_text(tag_m.group(1)).strip() if tag_m else ""
        if not tagline:
            tagline = re.sub(r"\s*Discussion\s*\|\s*Link\s*$", "", html_to_text(content, 200)).strip()
        web_m = re.search(r'href="([^"]*producthunt\.com/r/p/[^"]+)"', content)
        website = html.unescape(web_m.group(1)) if web_m else None
        out.append({
            "name": title,
            "tagline": tagline,
            "url": url,
            "website": website,
            "author": (e.findtext("a:author/a:name", default="", namespaces=ns) or "").strip(),
            "published": _iso_iso(e.findtext("a:published", default="", namespaces=ns)),
        })
    return out


def cmd_producthunt(args):
    items = _ph_entries()
    if args.keyword:
        kw = args.keyword.lower()
        items = [i for i in items if kw in (i["name"] + " " + i["tagline"]).lower()]
    if args.since_days:
        cut = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=args.since_days)
        keep = []
        for i in items:
            try:
                d = dt.datetime.strptime(i["published"], "%Y-%m-%d %H:%M UTC").replace(tzinfo=dt.timezone.utc)
                if d >= cut:
                    keep.append(i)
            except (TypeError, ValueError):
                keep.append(i)
        items = keep
    items = items[:args.limit] if args.limit else items
    return {"source": "Product Hunt / 最新产品", "query": {"keyword": args.keyword},
            "total_returned": len(items), "projects": items}


# --------------------------------------------------------------------------
# Reddit (via opencli browser: direct JSON is 403 on this network)
# --------------------------------------------------------------------------
def _run_opencli(args, timeout=60):
    exe = shutil.which("opencli")
    if not exe:
        raise FetchError("opencli not found (Reddit blocks direct requests; use opencli browser)")
    cmdline = '"' + exe + '" ' + " ".join('"' + a.replace('"', '\\"') + '"' for a in args)
    try:
        r = subprocess.run(cmdline, shell=True, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as e:
        raise FetchError(f"opencli failed: {e}")
    return r.stdout or ""


def _opencli_env(stdout):
    idx = stdout.find("Update available")
    if idx >= 0:
        stdout = stdout[:idx]
    start = stdout.find("{")
    if start < 0:
        return None
    try:
        return json.loads(stdout[start:])
    except ValueError:
        return None


def _reddit_body(url, session):
    _run_opencli(["browser", "open", url, "--session", session, "--window", "background"])
    for _ in range(10):
        time.sleep(1.5)
        env = _opencli_env(_run_opencli(["browser", "eval", "document.body.innerText", "--session", session]))
        if env and env.get("ok") and isinstance(env.get("data"), str):
            body = env["data"]
            if '"children"' in body:
                return body
    return None


REDDIT_SEARCH_JS = (
    "Array.from(document.querySelectorAll('a[href*=\"/comments/\"]'))"
    ".map(function(a){return a.getAttribute('href')+'\\t'+a.innerText.trim().replace(/\\s+/g,' ')})"
    ".slice(0,40).join('\\n')"
)


def _reddit_search_html(s, query, sort, t, session):
    """Reddit 的 search.json 会被拦截；改走 HTML 搜索页，再用 JS 取结果链接。"""
    url = (f"https://www.reddit.com/r/{s}/search/?q={urllib.parse.quote(query)}"
           f"&restrict_sr=1&sort={sort}&t={t}")
    _run_opencli(["browser", "open", url, "--session", session, "--window", "background"])
    for _ in range(8):
        time.sleep(1.5)
        env = _opencli_env(_run_opencli(["browser", "eval", REDDIT_SEARCH_JS, "--session", session]))
        if env and env.get("ok") and isinstance(env.get("data"), str) and "/comments/" in env["data"]:
            rows = []
            seen = set()
            for line in env["data"].split("\n"):
                parts = line.split("\t", 1)
                href = parts[0].strip()
                title = parts[1].strip() if len(parts) > 1 else ""
                m = re.search(r"/comments/([a-z0-9]+)/", href)
                if not m or m.group(1) in seen or not title:
                    continue
                seen.add(m.group(1))
                rows.append({
                    "title": title,
                    "subreddit": s,
                    "reddit_url": "https://www.reddit.com" + href if href.startswith("/") else href,
                    "score": None, "comments": None,
                    "note": "搜索结果（HTML 页无分数）",
                })
            if rows:
                return rows
    return []


def cmd_reddit(args):
    subs = [s.strip().strip("/") for s in (args.subreddit or "software").split(",") if s.strip()]
    out = []
    for s in subs:
        session = "appinn-rd"
        if args.query:
            try:
                out.extend(_reddit_search_html(s, args.query, args.sort, args.time, session))
            finally:
                _run_opencli(["browser", "close", "--session", session])
            continue
        if args.sort == "top":
            url = f"https://www.reddit.com/r/{s}/top/.json?t={args.time}&limit=25"
        else:
            url = f"https://www.reddit.com/r/{s}/{args.sort}/.json?limit=25"
        body = None
        try:
            body = _reddit_body(url, session)
        finally:
            _run_opencli(["browser", "close", "--session", session])
        if not body:
            raise FetchError(f"Reddit page did not return JSON for r/{s} (login/verification needed)")
        data = json.loads(body)
        for c in ((data.get("data") or {}).get("children") or []):
            p = c.get("data") or {}
            if p.get("stickied"):
                continue
            permalink = p.get("permalink") or ""
            external = p.get("url") or ""
            out.append({
                "title": p.get("title"),
                "subreddit": p.get("subreddit"),
                "author": p.get("author"),
                "score": p.get("score"),
                "comments": p.get("num_comments"),
                "created": _iso_ts(p.get("created_utc")),
                "reddit_url": ("https://www.reddit.com" + permalink) if permalink.startswith("/") else permalink,
                "link": external if external and not p.get("is_self") else None,
                "flair": p.get("link_flair_text"),
                "excerpt": html_to_text(p.get("selftext") or "", 220),
            })
    if args.keyword:
        kw = args.keyword.lower()
        out = [o for o in out if kw in ((o["title"] or "") + " " + (o["excerpt"] or "")).lower()]
    out = out[:args.limit] if args.limit else out
    return {"source": "Reddit " + ", ".join("r/" + s for s in subs),
            "query": {"subreddit": args.subreddit, "sort": args.sort, "time": args.time,
                      "query": args.query, "keyword": args.keyword},
            "total_returned": len(out), "posts": out}


# --------------------------------------------------------------------------
# GetFoss (free & open-source app directory, Next.js SSR pages)
# --------------------------------------------------------------------------
GETFOSS_PLATFORMS = ("windows", "macos", "linux", "android", "ios", "web", "command-line")
GETFOSS_CATEGORIES = ("ai", "developer", "productivity", "media", "privacy", "system",
                      "servers", "network", "communication", "graphics", "reading", "games", "other")


def _gf_page(path):
    html = _get("https://getfoss.space" + path, accept="text/html, application/xhtml+xml")
    return html


def _gf_parse_cards(page):
    out = []
    for b in page.split('<div class="card app-tile">')[1:]:
        href = re.search(r'href="(/app/[^"]+)"', b)
        if not href:
            continue
        url = "https://getfoss.space" + href.group(1).split("?")[0]
        slug = href.group(1).split("?")[0][len("/app/"):]
        name = re.search(r'<span translate="no">([^<]+)</span>', b)
        size = re.search(r'<span class="size">([^<]*)</span>', b)
        ver = re.search(r'<span class="v">([^<]*)</span>', b)
        lic = re.search(r'<span class="lic"[^>]*aria-label="([^"]*)"', b)
        cspan = re.search(r'<span class="c">(.*?)</span></span>', b, re.S)
        cat = re.search(r'<span class="cat-bdg">(.*?)</span>', b, re.S)
        cat_txt = html.unescape(re.sub(r"<[^>]+>", "", cat.group(1)).strip()) if cat else ""
        c_txt = html.unescape(re.sub(r"<[^>]+>", "", cspan.group(1)).strip()) if cspan else ""
        stars = None
        lang = None
        if c_txt:
            parts = c_txt.replace("★", "").split("·", 1)
            stars = parts[0].strip() or None
            lang = parts[1].strip() if len(parts) > 1 else None
        out.append({
            "name": html.unescape(name.group(1).strip()) if name else slug.split("/")[-1],
            "slug": slug,
            "url": url,
            "github": f"https://github.com/{slug}",
            "size": size.group(1).strip() if size else None,
            "version": ver.group(1).strip() if ver else None,
            "stars": stars,
            "language": lang,
            "license": html.unescape(lic.group(1)) if lic else None,
            "category": cat_txt or None,
            "recently_updated": 'title="Recently updated"' in b,
        })
    return out


def cmd_getfoss_list(args):
    platform = args.platform
    category = args.category
    if platform and category:
        raise SystemExit("getfoss list: --platform 和 --category 只能给一个")
    if not platform and not category:
        platform = "windows"
    path = f"/platform/{platform}" if platform else f"/category/{category}"
    html = _gf_page(path)
    items = _gf_parse_cards(html)
    if args.keyword:
        kw = args.keyword.lower()
        items = [i for i in items if kw in (i["name"] + " " + (i["license"] or "") + " " + (i["category"] or "")).lower()]
    items = items[:args.limit] if args.limit else items
    return {"source": f"GetFoss / {('platform ' + platform) if platform else ('category ' + category)}",
            "url": "https://getfoss.space" + path,
            "query": {"platform": platform, "category": category, "keyword": args.keyword},
            "total_returned": len(items), "apps": items}


def cmd_getfoss_app(args):
    slug = args.slug.strip().strip("/")
    if "/" not in slug:
        raise SystemExit("getfoss app: slug 要写成 owner/repo，如 rustdesk/rustdesk")
    html = _gf_page(f"/app/{slug}")
    out = {"slug": slug, "url": f"https://getfoss.space/app/{slug}",
           "github": f"https://github.com/{slug}"}
    for blk in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            j = json.loads(blk)
        except ValueError:
            continue
        items = j if isinstance(j, list) else [j]
        for it in items:
            if not isinstance(it, dict) or it.get("@type") != "SoftwareApplication":
                continue
            out.update({
                "name": it.get("name"),
                "description": it.get("description"),
                "version": it.get("softwareVersion"),
                "os": it.get("operatingSystem"),
                "category": it.get("applicationCategory"),
                "license": it.get("license"),
                "download_url": it.get("downloadUrl"),
                "image": it.get("image"),
                "updated": _iso_iso(it.get("dateModified")),
            })
            break
        if out.get("description"):
            break
    desc = re.search(r'<meta name="description" content="([^"]*)"', html)
    if desc and not out.get("description"):
        out["description"] = html.unescape(desc.group(1))
    return out


# --------------------------------------------------------------------------
# Chiphell (hardware / digital enthusiast forum; Archiver pages only)
#
# www.chiphell.com/robots.txt disallows /search.php and /forum.php crawling,
# so this adapter only reads /archiver/ pages (thread + board lists).
# For keyword search use web_search "site:chiphell.com <词>" or let the user
# search in their browser, then read the thread with `chiphell topic <tid>`.
# --------------------------------------------------------------------------
CHIPHELL_BASE = "https://www.chiphell.com"
CHIPHELL_ARCHIVER = CHIPHELL_BASE + "/archiver/"
CHIPHELL_FORUMS = {
    "146": "电脑讨论(新)",
    "319": "原创分享(新)",
    "315": "相关讨论",
    "322": "家居",
    "328": "交易区",
    "317": '新品"纽斯"',
}
CHIPHELL_FORUM_ALIASES = {
    "电脑讨论": "146", "电脑讨论(新)": "146", "电脑讨论新": "146", "讨论": "146",
    "原创分享": "319", "原创分享(新)": "319", "原创分享新": "319", "分享": "319",
    "相关讨论": "315", "家居": "322",
    "交易区": "328", "交易": "328",
    "新品纽斯": "317", "新品": "317", '新品"纽斯"': "317",
}


def _chiphell_fid(value):
    if not value:
        return "146"
    raw = str(value).strip()
    if raw.isdigit():
        return raw
    if raw in CHIPHELL_FORUM_ALIASES:
        return CHIPHELL_FORUM_ALIASES[raw]
    low = raw.lower().replace(" ", "")
    for alias, fid in CHIPHELL_FORUM_ALIASES.items():
        if alias.lower() == low:
            return fid
    raise SystemExit(
        "chiphell: 未知板块 %r；可用 fid 或名称：%s"
        % (value, "、".join(f"{k}={v}" for k, v in CHIPHELL_FORUMS.items()))
    )


def _chiphell_clean(raw):
    text = html.unescape(re.sub(r"<[^>]+>", "", raw or ""))
    return re.sub(r"\s+", " ", text).strip()


def _chiphell_pages(page_html):
    nums = [int(n) for n in re.findall(r"[?&](?:amp;)?page=(\d+)", page_html or "")]
    return max(nums) if nums else 1


def _chiphell_list_page(fid, page):
    url = CHIPHELL_ARCHIVER + f"fid-{fid}.html"
    if page > 1:
        url += f"?page={page}"
    page_html = _get(url, accept="text/html, application/xhtml+xml")
    topics = []
    for m in re.finditer(
        r'<li><a href="tid-(\d+)\.html">(.*?)</a>\s*(?:\((\d+)\s*篇回复\))?',
        page_html,
        re.S,
    ):
        tid = int(m.group(1))
        title = _chiphell_clean(m.group(2))
        if not title:
            continue
        replies = int(m.group(3)) if m.group(3) else 0
        topics.append({
            "id": tid,
            "title": title,
            "url": f"{CHIPHELL_BASE}/thread-{tid}-1-1.html",
            "archiver_url": f"{CHIPHELL_ARCHIVER}tid-{tid}.html",
            "replies": replies,
        })
    return topics, _chiphell_pages(page_html)


def cmd_chiphell_list(args):
    fid = _chiphell_fid(args.board or args.fid)
    forum_name = CHIPHELL_FORUMS.get(fid, fid)
    start_page = max(1, args.page)
    pages = max(1, args.pages)
    seen = set()
    topics = []
    total_pages = None
    for page_no in range(start_page, start_page + pages):
        page_topics, page_total = _chiphell_list_page(fid, page_no)
        total_pages = page_total if total_pages is None else max(total_pages, page_total)
        if not page_topics:
            break
        for t in page_topics:
            if t["id"] not in seen:
                seen.add(t["id"])
                topics.append(t)
        if page_no >= page_total:
            break
    if args.keyword:
        kw = args.keyword.lower()
        topics = [t for t in topics if kw in t["title"].lower()]
    total_found = len(topics)
    if args.limit:
        topics = topics[:args.limit]
    return {
        "source": "Chiphell / " + forum_name,
        "url": CHIPHELL_ARCHIVER + f"fid-{fid}.html",
        "query": {
            "fid": fid,
            "board": forum_name,
            "keyword": args.keyword,
            "page": start_page,
            "pages": pages,
            "limit": args.limit,
        },
        "total_pages": total_pages,
        "total_found": total_found,
        "total_returned": len(topics),
        "topics": topics,
    }


def _chiphell_parse_topic(page_html, page_no):
    title_match = re.search(r"<title>(.*?)</title>", page_html, re.S)
    title = ""
    if title_match:
        title = html.unescape(title_match.group(1)).split(" - ")[0].strip()
    forum_match = re.search(
        r'href="\?fid-(\d+)\.html">([^<]+)</a>', page_html, re.S
    )
    forum_id = forum_match.group(1) if forum_match else None
    forum_name = _chiphell_clean(forum_match.group(2)) if forum_match else None
    if not forum_name and forum_id:
        forum_name = CHIPHELL_FORUMS.get(forum_id)

    marks = list(re.finditer(r'<p class="author">\s*(.*?)</p>', page_html, re.S))
    posts = []
    for idx, mark in enumerate(marks):
        head = mark.group(1)
        end = marks[idx + 1].start() if idx + 1 < len(marks) else len(page_html)
        body_html = page_html[mark.end():end]
        stop = re.search(r'<div class="page">|<div id="end">', body_html)
        if stop:
            body_html = body_html[:stop.start()]

        author_m = re.search(r"<strong>(.*?)</strong>", head, re.S)
        if not author_m:
            author_m = re.search(r"<a\b[^>]*>(.*?)</a>", head, re.S)
        author = _chiphell_clean(author_m.group(1)) if author_m else ""
        date_m = re.search(r"发表于\s*(.*?)\s*(?:<br|$)", head, re.S)
        posted = _chiphell_clean(date_m.group(1)) if date_m else ""
        subject = ""
        subj_m = re.match(r"\s*<h3>(.*?)</h3>", body_html, re.S)
        if subj_m:
            subject = _chiphell_clean(subj_m.group(1))
            body_html = body_html[subj_m.end():]
        text = html_to_text(body_html)
        if not text and not subject:
            continue
        post = {
            "author": author,
            "posted": posted,
            "subject": subject,
            "text": text,
        }
        posts.append(post)
    return title, forum_id, forum_name, posts


def cmd_chiphell_topic(args):
    tid = int(args.id)
    start_page = max(1, args.page)
    want = args.posts if args.posts and args.posts > 0 else 30
    want = min(want, 300)
    max_len = args.max_len if args.max_len is not None else 2000
    posts = []
    title = ""
    forum_id = None
    forum_name = None
    total_pages = None
    page_no = start_page
    while len(posts) < want:
        url = CHIPHELL_ARCHIVER + f"tid-{tid}.html"
        if page_no > 1:
            url += f"?page={page_no}"
        try:
            page_html = _get(url, accept="text/html, application/xhtml+xml")
        except FetchError:
            if posts:
                break
            raise
        t, fid, fname, page_posts = _chiphell_parse_topic(page_html, page_no)
        if not title and t:
            title = t
        if not forum_id and fid:
            forum_id = fid
        if not forum_name and fname:
            forum_name = fname
        pages_here = _chiphell_pages(page_html)
        total_pages = pages_here if total_pages is None else max(total_pages, pages_here)
        if not page_posts:
            break
        posts.extend(page_posts)
        if page_no >= total_pages:
            break
        page_no += 1
    if not posts:
        raise FetchError(f"Chiphell thread {tid} 没有解析到帖子（页面结构可能变化）")
    posts = posts[:want]
    index = 0
    links = []
    for post in posts:
        index += 1
        post["index"] = index
        if max_len and max_len > 0 and len(post["text"]) > max_len:
            post["text"] = post["text"][:max_len].rstrip() + "…"
        for u in extract_links_plain(post["text"], limit=5):
            if u not in links:
                links.append(u)
    if start_page == 1 and posts:
        # keep stable field order: index first
        ordered = []
        for post in posts:
            ordered.append({
                "index": post["index"],
                "author": post["author"],
                "posted": post["posted"],
                "subject": post["subject"],
                "text": post["text"],
            })
        posts = ordered
    return {
        "source": "Chiphell / " + (forum_name or "帖子"),
        "id": tid,
        "title": title,
        "url": f"{CHIPHELL_BASE}/thread-{tid}-1-1.html",
        "archiver_url": f"{CHIPHELL_ARCHIVER}tid-{tid}.html",
        "forum": {"id": forum_id, "name": forum_name},
        "query": {
            "tid": tid,
            "page": start_page,
            "posts": want,
            "max_len": max_len,
        },
        "total_pages": total_pages,
        "posts_returned": len(posts),
        "links": links[:10],
        "posts": posts,
    }


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def _print(obj):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv=None):
    p = argparse.ArgumentParser(description="其他社区只读读取器（V2EX / GitHub / Hacker News / Product Hunt / Reddit / GetFoss / Chiphell）")
    sub = p.add_subparsers(dest="site", required=True)

    v = sub.add_parser("v2ex", help="V2EX：节点帖子列表 / 单帖详情")
    vsub = v.add_subparsers(dest="action", required=True)
    vl = vsub.add_parser("list", help="节点或全站帖子列表")
    vl.add_argument("--node", default=None, help="节点名或中文：create/分享创造、share、software、opensource、ai-tools…")
    vl.add_argument("--order", default=None, choices=["hot", "latest"], help="不指定 node 时用：热门/最新")
    vl.add_argument("--keyword", default=None, help="本地按标题/正文子串过滤")
    vl.add_argument("--since-days", type=int, default=None)
    vl.add_argument("--page", type=int, default=1, help="节点第几页（每页 10 条）")
    vl.add_argument("--limit", type=int, default=20)
    vl.set_defaults(func=cmd_v2ex_list)
    vt = vsub.add_parser("topic", help="单帖正文 + 可选回复")
    vt.add_argument("id", type=int)
    vt.add_argument("--replies", type=int, default=0)
    vt.set_defaults(func=cmd_v2ex_topic)
    vn = vsub.add_parser("nodes", help="带话题的节点（分享/软件/开源/工具…）")
    vn.add_argument("--limit", type=int, default=30)
    vn.set_defaults(func=cmd_v2ex_nodes)

    g = sub.add_parser("github", help="GitHub 项目搜索")
    g.add_argument("query", nargs="?", default="", help="搜索词，如 'windows file manager'")
    g.add_argument("--topic", default=None, help="限定 topic，如 windows / cli / selfhosted")
    g.add_argument("--language", default=None)
    g.add_argument("--stars", type=int, default=None, help="最低 star 数")
    g.add_argument("--sort", default="stars", choices=["stars", "updated", "forks", "best-match"])
    g.add_argument("--limit", type=int, default=15)
    g.set_defaults(func=cmd_github)

    h = sub.add_parser("hackernews", help="Hacker News：Show HN / 搜索")
    h.add_argument("query", nargs="?", default="", help="搜索词（留空则取最新 Show HN）")
    h.add_argument("--show-hn", action="store_true", default=False, help="只看 Show HN")
    h.add_argument("--min-points", type=int, default=None)
    h.add_argument("--limit", type=int, default=20)
    h.set_defaults(func=cmd_hackernews)

    ph = sub.add_parser("producthunt", help="Product Hunt 最新产品（Atom feed）")
    ph.add_argument("--keyword", default=None, help="本地按名称/简介过滤")
    ph.add_argument("--since-days", type=int, default=None)
    ph.add_argument("--limit", type=int, default=20)
    ph.set_defaults(func=cmd_producthunt)

    rd = sub.add_parser("reddit", help="Reddit 帖子/板块（经 opencli 浏览器；直连 403）")
    rd.add_argument("subreddit", nargs="?", default="software",
                    help="板块名，多个用逗号：software,selfhosted,opensource,Windows11")
    rd.add_argument("--sort", default="top", choices=["top", "hot", "new", "rising"])
    rd.add_argument("--time", default="week", choices=["day", "week", "month", "year", "all"])
    rd.add_argument("--query", default=None, help="板块内搜索关键词")
    rd.add_argument("--keyword", default=None, help="本地按标题/正文过滤")
    rd.add_argument("--limit", type=int, default=15)
    rd.set_defaults(func=cmd_reddit)

    gf = sub.add_parser("getfoss", help="GetFoss：免费开源 App 目录（按平台/分类）")
    gfsub = gf.add_subparsers(dest="action", required=True)
    gl = gfsub.add_parser("list", help="平台或分类下的开源 App（默认 windows）")
    gl.add_argument("--platform", default=None, choices=list(GETFOSS_PLATFORMS))
    gl.add_argument("--category", default=None, choices=list(GETFOSS_CATEGORIES))
    gl.add_argument("--keyword", default=None, help="本地按名称/许可证/分类过滤")
    gl.add_argument("--limit", type=int, default=20)
    gl.set_defaults(func=cmd_getfoss_list)
    ga = gfsub.add_parser("app", help="单个 App 详情（JSON-LD）")
    ga.add_argument("slug", help="owner/repo，如 rustdesk/rustdesk")
    ga.set_defaults(func=cmd_getfoss_app)

    ch = sub.add_parser("chiphell", help="Chiphell：硬件/数码论坛板块列表与帖子（只读 Archiver）")
    chsub = ch.add_subparsers(dest="action", required=True)
    cl = chsub.add_parser("list", help="板块帖子列表（Archiver）")
    cl.add_argument("--fid", default=None, help="板块 id；默认 146")
    cl.add_argument("--board", default=None, help="板块名，如 电脑讨论(新)/原创分享(新)/家居/交易区/新品纽斯")
    cl.add_argument("--keyword", default=None, help="本地按标题子串过滤（只匹配已抓取的页面）")
    cl.add_argument("--page", type=int, default=1, help="起始页（默认 1）")
    cl.add_argument("--pages", type=int, default=1, help="抓取连续多少页（默认 1；配 --keyword 可多扫几页）")
    cl.add_argument("--limit", type=int, default=30)
    cl.set_defaults(func=cmd_chiphell_list)
    ct = chsub.add_parser("topic", help="帖子正文 + 回复（Archiver，免登录）")
    ct.add_argument("id", type=int, help="帖子 id，如 https://www.chiphell.com/thread-2723055-1-1.html -> 2723055")
    ct.add_argument("--page", type=int, default=1, help="起始页（默认 1）")
    ct.add_argument("--posts", type=int, default=30, help="最多读取多少楼（默认 30，跨页自动续读）")
    ct.add_argument("--max-len", type=int, default=2000, help="每楼正文最多字符（0=不限，默认 2000）")
    ct.set_defaults(func=cmd_chiphell_topic)

    args = p.parse_args(argv)
    try:
        _print(args.func(args))
    except FetchError as e:
        sys.stderr.write(f"request failed: {e}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
