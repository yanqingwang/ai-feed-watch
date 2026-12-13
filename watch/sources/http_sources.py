"""免登录的公开源：Hacker News / GitHub / arXiv / Hugging Face / Product Hunt。

这些在云 runner 与本机都能跑，是「海外 AI 信息密度最高且稳定」的一批。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

import requests

from . import Item

UA = "feed-watch/0.1 (+https://github.com/yanqingwang)"
TIMEOUT = 20


def _get(url: str, **kw):
    headers = {"User-Agent": UA, **kw.pop("headers", {})}
    return requests.get(url, headers=headers, timeout=TIMEOUT, allow_redirects=True, **kw)


def hn_algolia(cfg: dict) -> list[Item]:
    """Hacker News：按多个关键词查最近的 AI 故事，合并去重。

    Algolia 的 query 是全文检索，不支持 "A OR B" 语法，所以逐词查询再合并。
    """
    words = cfg.get("queries") or [cfg.get("query", "AI")]
    limit = int(cfg.get("limit", 12))
    min_points = int(cfg.get("min_points", 30))
    days = int(cfg.get("days", 3))
    since = int(datetime.now(timezone.utc).timestamp()) - days * 86400
    seen: dict[str, Item] = {}
    for word in words:
        url = (
            "https://hn.algolia.com/api/v1/search"
            f"?query={requests.utils.quote(word)}&tags=story"
            f"&numericFilters=created_at_i>{since},points>{min_points}"
            f"&hitsPerPage={max(limit, 20)}"
        )
        try:
            data = _get(url).json()
        except Exception:
            continue
        for h in data.get("hits", []):
            oid = h.get("objectID")
            if not oid or oid in seen:
                continue
            seen[oid] = Item(
                id=f"hn:{oid}",
                title=h.get("title") or "",
                url=h.get("url") or f"https://news.ycombinator.com/item?id={oid}",
                published=(h.get("created_at") or "")[:19],
                summary=f"{h.get('points', 0)} points · {h.get('num_comments', 0)} comments",
                extra={"discuss": f"https://news.ycombinator.com/item?id={oid}"},
            )
    items = sorted(seen.values(), key=lambda i: i.published, reverse=True)
    return items[:limit]


def github_search(cfg: dict) -> list[Item]:
    """GitHub：近 N 天新建/升温的 AI 仓库（近似 trending）。"""
    days = int(cfg.get("days", 14))
    min_stars = int(cfg.get("min_stars", 200))
    limit = int(cfg.get("limit", 10))
    since = (datetime.now(timezone.utc) - __import__("datetime").timedelta(days=days)).strftime("%Y-%m-%d")
    q = f"created:>{since} stars:>{min_stars}"
    if cfg.get("topic"):
        q += f" topic:{cfg['topic']}"
    elif cfg.get("query"):
        q += f" {cfg['query']}"
    url = f"https://api.github.com/search/repositories?q={requests.utils.quote(q)}&sort=stars&order=desc&per_page={limit}"
    data = _get(url).json()
    out = []
    for r in data.get("items", []):
        out.append(
            Item(
                id=f"gh:{r['id']}",
                title=f"{r['full_name']} — {r.get('description') or ''}"[:200],
                url=r["html_url"],
                published=(r.get("created_at") or "")[:10],
                summary=f"★ {r.get('stargazers_count', 0)} · {r.get('language') or '—'}",
            )
        )
    return out


def arxiv(cfg: dict) -> list[Item]:
    """arXiv：cs.AI / cs.CL / cs.LG 最新提交。"""
    cats = cfg.get("categories", ["cs.AI"])
    limit = int(cfg.get("limit", 10))
    q = " OR ".join(f"cat:{c}" for c in cats)
    url = (
        "https://arxiv.org/api/query?search_query="
        + requests.utils.quote(q)
        + f"&sortBy=submittedDate&sortOrder=descending&max_results={limit}"
    )
    xml = _get(url).text
    root = ET.fromstring(xml)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in root.findall("a:entry", ns):
        eid = (e.findtext("a:id", "", ns) or "").strip()
        title = re.sub(r"\s+", " ", e.findtext("a:title", "", ns) or "").strip()
        published = (e.findtext("a:published", "", ns) or "")[:10]
        out.append(Item(id=f"arxiv:{eid.split('/')[-1]}", title=title, url=eid, published=published))
    return out


def hf_daily(cfg: dict) -> list[Item]:
    """Hugging Face Daily Papers（走 hf-mirror 镜像，国内直连）。"""
    limit = int(cfg.get("limit", 10))
    base = cfg.get("mirror", "https://hf-mirror.com")
    data = _get(f"{base}/api/daily_papers?limit={limit}").json()
    out = []
    for p in data:
        paper = p.get("paper") or {}
        pid = paper.get("id") or p.get("paper_id") or ""
        title = paper.get("title") or p.get("title") or ""
        out.append(
            Item(
                id=f"hf:{pid}",
                title=title[:250],
                url=f"https://huggingface.co/papers/{pid}",
                published=(p.get("publishedAt") or "")[:10],
                summary=f"👍 {paper.get('upvotes', p.get('upvotes', 0))}",
            )
        )
    return out


def producthunt(cfg: dict) -> list[Item]:
    """Product Hunt 官方 Atom feed（海外新品，AI 占比高）。"""
    limit = int(cfg.get("limit", 10))
    xml = _get("https://www.producthunt.com/feed").text
    root = ET.fromstring(xml)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in root.findall("a:entry", ns)[:limit]:
        link_el = e.find("a:link", ns)
        link = link_el.get("href") if link_el is not None else ""
        eid = (e.findtext("a:id", "", ns) or link).strip()
        out.append(
            Item(
                id=f"ph:{eid}",
                title=re.sub(r"\s+", " ", e.findtext("a:title", "", ns) or "").strip()[:200],
                url=link,
                published=(e.findtext("a:updated", "", ns) or e.findtext("a:published", "", ns) or "")[:19],
                summary=re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", e.findtext("a:content", "", ns) or e.findtext("a:summary", "", ns) or "")).strip()[:160],
            )
        )
    return out


REGISTRY = {
    "hn": hn_algolia,
    "github": github_search,
    "arxiv": arxiv,
    "huggingface": hf_daily,
    "producthunt": producthunt,
}
