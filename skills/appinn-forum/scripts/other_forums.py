#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Multi-forum reader for the appinn-forum skill.

Read-only helper covering other software-sharing communities besides
小众软件论坛.  Sites:

  v2ex      V2EX (www.v2ex.com)        public JSON API, no login
  github    GitHub project search      api.github.com/search (60 req/h without token)
  hackernews Hacker News "Show HN"     hn.algolia.com public API

The 小众软件论坛 reader lives in appinn_forum.py and is used for that site.
Everything here is GET only and prints UTF-8 JSON to stdout.
"""
import argparse
import datetime as dt
import html
import json
import re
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
    "tools": "工具",
    "programmer": "程序员",
}
# V2EX node aliases the user may say in Chinese.
V2EX_NODE_ALIASES = {
    "分享创造": "create", "分享发现": "share", "软件": "software",
    "开源软件": "opensource", "创造者": "starter", "程序员": "programmer",
}


class FetchError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------
def _get(url, tries=2, timeout=30):
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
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
# CLI
# --------------------------------------------------------------------------
def _print(obj):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv=None):
    p = argparse.ArgumentParser(description="其他软件分享社区只读读取器（V2EX / GitHub / Hacker News）")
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

    args = p.parse_args(argv)
    try:
        _print(args.func(args))
    except FetchError as e:
        sys.stderr.write(f"request failed: {e}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
