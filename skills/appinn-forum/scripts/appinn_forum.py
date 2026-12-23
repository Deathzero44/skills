#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only helper for the 小众软件论坛 (meta.appinn.net, Discourse).

Commands:
  list      topic list with filters (category/tag/keyword/order/period)
  topic     single topic: full text, links, metadata; optional comments
  trending  what is hot right now across the forum (top daily)
  info      categories, tags, or one topic's raw markdown

Every command prints JSON to stdout (utf-8).  Nothing here logs in or writes
to the forum: only GET requests.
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

BASE = "https://meta.appinn.net"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
# Tag used by moderators for paid promotion posts; filtered out by default.
PROMO_TAGS = {"高级推广", "推广", "广告", "sponsored"}
CATEGORY_NAMES = {
    10: "发现频道", 7: "问题求助", 6: "讨论分享", 96: "安全情报",
    5: "闲聊灌水", 26: "我最喜爱", 13: "大家的板块", 25: "论坛使用说明",
    69: "站点反馈", 74: "Discourse", 1: "无重点",
}
DISCOVERY_NAMES = {"发现频道", "发现", "faxian", "discovery", "发现频道 / 发现"}
# Hosts that are never the software's own home (CDN, avatars, forum itself).
JUNK_HOSTS = ("h2cdn.appinn.me", "meta-edge.appinn.com", "static3cdn.appinn.com",
              "images3cdn.appinn.com", "meta.appinn.net")
CODE_HOSTS = ("github.com", "gitee.com", "gitlab.com", "codeberg.org",
              "sourceforge.net", "bitbucket.org")
# Link text that almost never points to the product itself.
JUNK_TEXT = re.compile(
    r"^(github|github releases|releases?|下载|官网|官方网站|网站|homepage|"
    r"home|download|下载地址|下载入口|项目地址|仓库|源代码|源码|readme|"
    r"discord|telegram|twitter|x|微博|b站|哔哩哔哩|知乎|小红书|github\.com|"
    r"microsoft store|app store|google play|steam|官网下载|中文官网|文档|docs|"
    r"wiki|issue|issues|releases|参与讨论|原文|来源|链接|这里|点击这里|"
    r"点此|here|link|查看|了解更多|appinn)$", re.I)
JUNK_SUBSTR = ("discord.gg", "t.me/", "telegram", "twitter.com", "x.com/",
               "weibo.com", "bilibili.com", "xiaohongshu.com", "zhihu.com",
               "youtube.com", "youtu.be", "facebook.com", "instagram.com")
IMG_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".svg")


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------
class FetchError(RuntimeError):
    pass


def _get(url, accept=None, tries=2, timeout=30):
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept": accept or "application/json, text/plain, */*",
        })
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (500, 502, 503) and attempt < tries - 1:
                time.sleep(1 + attempt * 2)
                continue
            if e.code == 429 and attempt < tries - 1:
                # The forum asks for a full minute between hits; one short
                # retry is cheap, then fail fast instead of hanging minutes.
                time.sleep(10)
                continue
            break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            time.sleep(1 + attempt * 2)
    raise FetchError(f"{url} -> {last}")


def get_json(url, **kw):
    return json.loads(_get(url, **kw))


# --------------------------------------------------------------------------
# HTML helpers
# --------------------------------------------------------------------------
_BLOCK_TAGS = ("p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
               "blockquote", "pre", "table", "tr", "section", "article", "figure")


def html_to_text(cooked, max_len=None):
    """HTML -> readable plain text (keeps paragraph breaks, drops tags)."""
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", cooked or "")
    # Drop image lightbox wrappers entirely: they only carry alt text and
    # dimensions ("image871×593 37 KB") which pollutes the readable text.
    s = re.sub(r"(?is)<div[^>]*class=[\"'][^\"']*lightbox-wrapper[^\"']*[\"'][^>]*>.*?</div>\s*(?:</div>)?", " ", s)
    s = re.sub(r"(?i)<img[^>]*>", " ", s)
    s = re.sub(r"(?is)<a\b[^>]*>(.*?)</a>", r"\1", s)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</?(?:" + "|".join(_BLOCK_TAGS) + r")(?:\s[^>]*)?>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = s.replace("\u00a0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    s = "\n".join(line.strip() for line in s.split("\n"))
    s = s.strip()
    # Keep post numbering ("1楼", "2楼") out of the text but retain the order.
    s = re.sub(r"^\d+楼\s*", "", s)
    if max_len and len(s) > max_len:
        s = s[:max_len].rstrip() + "…"
    return s


def _abs(href):
    href = html.unescape(href).strip()
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("/"):
        return BASE + href
    return href


def _is_junk_link(url, text=""):
    u = url.lower()
    if any(h in u for h in JUNK_HOSTS):
        return True
    if u.endswith(IMG_EXT) or "/uploads/short-url/" in u:
        return True
    if any(j in u for j in JUNK_SUBSTR):
        return True
    t = re.sub(r"\s+", " ", (text or "")).strip().lower()
    if not t:
        return False
    return bool(JUNK_TEXT.match(t))


def extract_links(cooked, limit=12):
    """Product-ish links from the first post, ranked by how likely they are
    the software's own home: code hosts first, then official sites."""
    seen = {}
    for m in re.finditer(r"(?is)<a\b([^>]*?)>(.*?)</a>", cooked or ""):
        attrs, inner = m.group(1), m.group(2)
        hm = re.search(r'(?i)\bhref\s*=\s*"([^"]*)"', attrs) or \
            re.search(r"(?i)\bhref\s*=\s*'([^']*)'", attrs)
        if not hm:
            continue
        url = _abs(hm.group(1))
        if not url.lower().startswith(("http://", "https://")):
            continue
        text = html.unescape(re.sub(r"<[^>]+>", "", inner))
        text = re.sub(r"\s+", " ", text).strip()
        if _is_junk_link(url, text):
            continue
        # Forum's own topic links (quotes / replies) are never the product home.
        if "meta.appinn.net/t/" in url:
            continue
        host = urllib.parse.urlparse(url).netloc.lower()
        score = 0
        if any(host == h or host.endswith("." + h) for h in CODE_HOSTS):
            score += 3
        if any(host == h or host.endswith("." + h) for h in CODE_HOSTS):
            # Prefer the repository root over deep release pages.
            path = urllib.parse.urlparse(url).path.strip("/")
            if path and "/" in path:
                score += 1
        elif text and not re.match(r"^(https?://|www\.)", text, re.I) and len(text) <= 24:
            score += 2  # short descriptive label, likely the official site
        if host not in seen:
            seen[host] = [score, []]
        seen[host][0] = max(seen[host][0], score)
        if url not in seen[host][1] and len(seen[host][1]) < 2:
            seen[host][1].append(url)
    out = []
    for host, (score, urls) in sorted(seen.items(), key=lambda kv: -kv[1][0]):
        for u in urls:
            out.append(u)
    # stable: code-host links first, then others
    out.sort(key=lambda u: 0 if any(h in urllib.parse.urlparse(u).netloc.lower() for h in CODE_HOSTS) else 1)
    return out[:limit]


def extract_first_image(cooked):
    for m in re.finditer(r'(?is)<img\b[^>]*?\bsrc\s*=\s*"([^"]+)"', cooked or ""):
        src = _abs(m.group(1))
        if "avatar" not in src.lower():
            return src
    return None


# --------------------------------------------------------------------------
# Topic shaping
# --------------------------------------------------------------------------
def _iso(s):
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(
            dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return s


def topic_brief(t, users=None):
    tags = [x.get("name") for x in (t.get("tags") or []) if x.get("name")]
    # topic list payload has tag names only on some endpoints; keep both shapes
    tags = [x if isinstance(x, str) else x.get("name") for x in tags]
    cat = t.get("category_id")
    poster = None
    if users:
        posters = t.get("posters") or [{}]
        u = users.get(str(posters[0].get("user_id")))
        if u:
            poster = u.get("name") or u.get("username")
    if poster is None and t.get("last_poster_username"):
        poster = t.get("last_poster_username")
    excerpt = html_to_text(t.get("excerpt") or "", 200)
    if not excerpt:
        excerpt = (t.get("title") or "").strip()
    return {
        "id": t.get("id"),
        "title": t.get("title"),
        "url": f"{BASE}/t/topic/{t.get('id')}",
        "category_id": cat,
        "category": CATEGORY_NAMES.get(cat, str(cat)),
        "tags": tags,
        "created": _iso(t.get("created_at")),
        "last_active": _iso(t.get("bumped_at") or t.get("last_posted_at")),
        "replies": t.get("posts_count", 1) - 1 if t.get("posts_count") else t.get("reply_count"),
        "views": t.get("views"),
        "likes": t.get("like_count"),
        "excerpt": excerpt,
        "poster": poster,
        "pinned": bool(t.get("pinned") or t.get("pinned_globally")),
    }


def _filter_topics(topics, include_pinned=False, include_promo=False,
                   category=None, tag=None, keyword=None, since_days=None,
                   min_likes=None, min_views=None):
    out = []
    now = dt.datetime.now(dt.timezone.utc)
    for t in topics:
        tags = []
        for x in (t.get("tags") or []):
            tags.append(x if isinstance(x, str) else x.get("name"))
        tags = [x for x in tags if x]
        if not include_promo and (set(tags) & PROMO_TAGS):
            continue
        if not include_pinned and (t.get("pinned") or t.get("pinned_globally")):
            continue
        if category is not None and t.get("category_id") != category:
            continue
        if tag and tag.lower() not in [x.lower() for x in tags]:
            continue
        if keyword:
            hay = (t.get("title") or "") + " " + html_to_text(t.get("excerpt") or "")
            if keyword.lower() not in hay.lower():
                continue
        if since_days:
            created = t.get("created_at")
            if created:
                try:
                    c = dt.datetime.fromisoformat(created.replace("Z", "+00:00"))
                    if (now - c).days > since_days:
                        continue
                except ValueError:
                    pass
        if min_likes is not None and (t.get("like_count") or 0) < min_likes:
            continue
        if min_views is not None and (t.get("views") or 0) < min_views:
            continue
        out.append(t)
    return out


def _topics_url(category, tag, order, period, page, keyword):
    """Resolve a list endpoint from the user's inputs."""
    if keyword:
        q = keyword
        # Category / tag are applied as client-side filters (see _filter_topics):
        # the forum's search engine does not reliably support `#tag` / `#id`.
        if order:
            q += f" order:{order}"
        params = {"q": q}
        if page:
            params["page"] = page
        return f"{BASE}/search.json?" + urllib.parse.urlencode(params)
    if tag:
        base = f"{BASE}/tag/{urllib.parse.quote(tag)}.json"
    elif category is not None:
        base = f"{BASE}/c/{category}.json"
    else:
        base = f"{BASE}/latest.json"
    params = {}
    if order:
        params["order"] = order
    if period:
        params["period"] = period
    if page and page > 0:
        params["page"] = page
    return base + ("?" + urllib.parse.urlencode(params) if params else "")


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------
def cmd_list(args):
    cat = args.category
    if isinstance(cat, str) and not cat.isdigit():
        low = cat.lower()
        if low in DISCOVERY_NAMES:
            cat = 10
        else:
            cats = get_json(f"{BASE}/categories.json")["category_list"]["categories"]
            hit = [c for c in cats if low in (c.get("name") or "").lower()
                   or low == (c.get("slug") or "").lower()]
            if not hit:
                raise SystemExit(f"unknown category {cat!r}; known: "
                                 + ", ".join(f"{c['id']}={c['name']}" for c in cats))
            cat = hit[0]["id"]
    elif isinstance(cat, str):
        cat = int(cat)

    order = args.order
    period = args.period
    if period and not order:
        order = "likes"  # period only makes sense with an order; likes is the useful default
    if order and order not in ("likes", "views", "activity", "created", "posters"):
        raise SystemExit(f"unknown order {order!r}; use likes|views|activity|created|posters")

    url = _topics_url(cat, args.tag, order, period, args.page, args.keyword)
    data = get_json(url)
    # search.json already returns relevance-ranked hits (a keyword may match a
    # tag or excerpt, not the title), so only the local list endpoints need a
    # keyword substring filter.
    keyword = args.keyword if "topic_list" in data else None
    if "topic_list" in data:
        raw = data["topic_list"]["topics"]
        more = data["topic_list"].get("more_topics_url")
    else:  # search.json
        raw = data.get("topics") or []
        more = None
        # search results are thin: no views / likes / posters. Enrich the
        # first few (the ones we actually show) from the topic endpoint.
    if raw and order in ("likes", "views") and not args.fast:
        need = min(len(raw), max(args.limit or 20, 10))
        enriched = 0
        for t in raw[:need]:
            if enriched >= 6:
                break  # rate-limit friendly cap: 6 detail calls per search
            try:
                d = get_json(f"{BASE}/t/{t['id']}.json")
                for k in ("views", "like_count", "posts_count", "reply_count",
                          "bumped_at", "last_posted_at", "created_at",
                          "category_id", "pinned", "pinned_globally"):
                    if d.get(k) is not None:
                        t[k] = d[k]
                if d.get("image_url"):
                    t["image_url"] = d["image_url"]
                t["_enriched"] = True
                enriched += 1
            except FetchError:
                break
        # Only trust the ranking if the top candidates were actually enriched;
        # otherwise leave the forum's own search order alone.
        if len([t for t in raw[:need] if t.get("_enriched")]) >= 2:
            if order == "likes":
                raw = sorted(raw, key=lambda x: (x.get("_enriched") is None,
                                                 -(x.get("like_count") or 0)))
            elif order == "views":
                raw = sorted(raw, key=lambda x: (x.get("_enriched") is None,
                                                 -(x.get("views") or 0)))
    users = {str(u.get("id")): u for u in data.get("users") or []}
    topics = _filter_topics(
        raw, include_pinned=args.include_pinned, include_promo=args.include_promo,
        category=cat, tag=args.tag, keyword=keyword,
        since_days=args.since_days, min_likes=args.min_likes,
        min_views=args.min_views)
    topics = topics[:args.limit] if args.limit else topics
    return {
        "source": "小众软件论坛",
        "query": {"url": url, "category": cat, "tag": args.tag,
                  "keyword": args.keyword, "order": order, "period": period,
                  "page": args.page},
        "total_returned": len(topics),
        "more": more,
        "topics": [topic_brief(t, users) for t in topics],
    }


def _fetch_markdown(topic_id, page=1):
    url = f"{BASE}/t/{topic_id}.md" + (f"?page={page}" if page and page > 1 else "")
    return _get(url, accept="text/markdown")


def cmd_topic(args):
    if args.raw:
        md = _fetch_markdown(args.id, args.page)
        return {"id": args.id, "url": f"{BASE}/t/topic/{args.id}", "markdown": md}
    data = get_json(f"{BASE}/t/{args.id}.json")
    posts = data.get("post_stream", {}).get("posts") or []
    first = posts[0] if posts else {}
    cooked = first.get("cooked") or ""
    title = data.get("title") or ""
    tags = [x.get("name") for x in (data.get("tags") or []) if isinstance(x, dict)]
    tags = [x for x in tags if x]
    cat = data.get("category_id")
    out = {
        "id": data.get("id"),
        "title": title,
        "url": f"{BASE}/t/topic/{data.get('id')}",
        "category": CATEGORY_NAMES.get(cat, str(cat)),
        "tags": tags,
        "author": {"username": first.get("username"), "name": first.get("name")},
        "created": _iso(data.get("created_at")),
        "last_active": _iso(data.get("last_posted_at")),
        "views": data.get("views"),
        "likes": data.get("like_count"),
        "replies": max(0, (data.get("posts_count") or 1) - 1),
        "text": html_to_text(cooked, args.max_len),
        "links": extract_links(cooked, args.max_links),
        "image": extract_first_image(cooked),
    }
    if args.comments:
        want = args.comments
        have = [p for p in posts if p.get("post_number") != 1 and p.get("post_type") == 1]
        page = 2
        # First page holds 20 posts; keep paging only if the caller wants
        # more comments than it already has (and there are more to fetch).
        while len(have) < want and page <= 5:
            try:
                more = get_json(f"{BASE}/t/{args.id}.json?page={page}")
            except FetchError:
                break
            batch = [p for p in (more.get("post_stream", {}).get("posts") or [])
                     if p.get("post_number") != 1 and p.get("post_type") == 1]
            if not batch:
                break
            have.extend(batch)
            page += 1
        comments = []
        for p in have[:want]:
            comments.append({
                "author": p.get("name") or p.get("username"),
                "username": p.get("username"),
                "created": _iso(p.get("created_at")),
                "text": html_to_text(p.get("cooked") or "", 300),
            })
        out["comments"] = comments
        out["comments_note"] = ("按时间顺序的最早几条回复; 共 "
                                f"{max(0, (data.get('posts_count') or 1) - 1)} 条回复")
    if args.raw:
        out["markdown"] = _fetch_markdown(args.id, 1)
    return out


def cmd_trending(args):
    data = get_json(f"{BASE}/top/daily.json")
    topics = _filter_topics(data["topic_list"]["topics"],
                            include_pinned=args.include_pinned,
                            include_promo=args.include_promo,
                            since_days=args.since_days,
                            min_likes=args.min_likes, min_views=args.min_views)
    if args.category is not None:
        topics = [t for t in topics if t.get("category_id") == args.category]
    users = {str(u.get("id")): u for u in data.get("users") or []}
    topics = topics[:args.limit]
    return {"source": "小众软件论坛 · 今日热门",
            "topics": [topic_brief(t, users) for t in topics]}


def cmd_info(args):
    if args.tags:
        data = get_json(f"{BASE}/tags.json")
        tags = [{"name": t.get("name"), "id": t.get("id"), "count": t.get("count")}
                for t in data.get("tags") or []]
        tags.sort(key=lambda x: -(x["count"] or 0))
        return {"tags": tags[:args.limit]}
    if args.categories:
        data = get_json(f"{BASE}/categories.json")
        cats = [{"id": c.get("id"), "name": c.get("name"),
                 "slug": c.get("slug"), "topics": c.get("topic_count")}
                for c in data["category_list"]["categories"]]
        return {"categories": cats}
    if args.raw:
        return {"id": args.raw, "markdown": _fetch_markdown(args.raw, args.page)}
    raise SystemExit("info needs --tags, --categories or --raw <topic_id>")


# --------------------------------------------------------------------------
def _print(obj):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass  # StringIO / already-UTF-8 stream (e.g. when imported as a module)
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv=None):
    p = argparse.ArgumentParser(
        description="小众软件论坛（meta.appinn.net）只读读取器：找软件项目、看帖子全文与评论")
    sub = p.add_subparsers(dest="cmd", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--include-pinned", action="store_true",
                        help="保留置顶帖（公告/推广位）")
    common.add_argument("--include-promo", action="store_true",
                        help="保留带「高级推广」标签的付费推广帖")

    q = sub.add_parser("list", parents=[common],
                       help="列出帖子：发现频道 / 标签 / 关键词，可按点赞、浏览量排序")
    q.add_argument("--category", default=None,
                   help="分类 id 或名称：10=发现频道(默认推荐)、7=问题求助、6=讨论分享；faxian 也可")
    q.add_argument("--tag", default=None, help="标签名，如 开源项目 / windows / ai / 效率工具")
    q.add_argument("--keyword", default=None, help="关键词（论坛搜索）")
    q.add_argument("--order", default=None, choices=["likes", "views", "activity", "created", "posters"],
                   help="排序：likes=点赞最多(口碑)、views=浏览最多、activity=最新活动、created=最新")
    q.add_argument("--period", default=None, choices=["daily", "weekly", "monthly", "quarterly", "yearly", "all"],
                   help="时间范围（与 order 搭配，如 order=likes period=monthly）")
    q.add_argument("--page", type=int, default=0, help="翻页，0 为第一页")
    q.add_argument("--limit", type=int, default=20, help="最多返回多少条")
    q.add_argument("--since-days", type=int, default=None, help="只要最近 N 天创建的帖子")
    q.add_argument("--min-likes", type=int, default=None, help="最低点赞数")
    q.add_argument("--min-views", type=int, default=None, help="最低浏览量")
    q.add_argument("--fast", action="store_true",
                   help="搜索时不补全点赞/浏览数（省请求、避开限流）")
    q.set_defaults(func=cmd_list)

    t = sub.add_parser("topic", help="读单帖：正文、官网/源码链接、首图，可选评论")
    t.add_argument("id", type=int, help="帖子 id（来自 URL 的 /t/topic/<id> 或 /t/<id>）")
    t.add_argument("--comments", type=int, default=0, help="附带前 N 条评论")
    t.add_argument("--max-len", type=int, default=None, help="正文最多字符数（默认全部）")
    t.add_argument("--max-links", type=int, default=12, help="最多返回多少个链接")
    t.add_argument("--page", type=int, default=1, help="配合 --raw 用：markdown 页码")
    t.add_argument("--raw", action="store_true", help="返回帖子原始 Markdown（含评论，官方 .md 接口）")
    t.set_defaults(func=cmd_topic)

    tr = sub.add_parser("trending", parents=[common], help="今日热门（全站）")
    tr.add_argument("--category", type=int, default=None, help="只看某分类 id")
    tr.add_argument("--limit", type=int, default=15)
    tr.add_argument("--since-days", type=int, default=None)
    tr.add_argument("--min-likes", type=int, default=None)
    tr.add_argument("--min-views", type=int, default=None)
    tr.set_defaults(func=cmd_trending)

    i = sub.add_parser("info", help="分类列表 / 标签列表 / 某帖 markdown")
    i.add_argument("--categories", action="store_true")
    i.add_argument("--tags", action="store_true")
    i.add_argument("--raw", type=int, default=None, metavar="TOPIC_ID")
    i.add_argument("--page", type=int, default=1)
    i.add_argument("--limit", type=int, default=40)
    i.set_defaults(func=cmd_info)

    args = p.parse_args(argv)
    try:
        _print(args.func(args))
    except FetchError as e:
        sys.stderr.write(f"request failed: {e}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
