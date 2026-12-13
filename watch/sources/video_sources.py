"""视频平台：YouTube（RSS，云端可用）与 Bilibili（公开接口，需 UA/Referer）。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

import requests

from . import Item, SkipSource

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"


def youtube_rss(cfg: dict) -> list[Item]:
    """频道新视频。国内直连 youtube.com 会 ERR_CONNECTION_RESET —— 云端 runner 正常。"""
    channels = cfg.get("channels") or []
    limit = int(cfg.get("limit_per_channel", 5))
    out: list[Item] = []
    errors = []
    for ch in channels:
        cid = ch.get("id") or ch if isinstance(ch, str) else ch.get("id")
        name = ch.get("name", cid) if isinstance(ch, dict) else cid
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
        try:
            r = requests.get(url, timeout=15, headers={"User-Agent": UA})
            if r.status_code != 200:
                errors.append(f"{name}: HTTP {r.status_code}")
                continue
        except requests.RequestException as e:
            errors.append(f"{name}: {type(e).__name__}")
            continue
        root = ET.fromstring(r.text)
        ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
        for e in root.findall("a:entry", ns)[:limit]:
            vid = e.findtext("yt:videoId", "", ns)
            out.append(
                Item(
                    id=f"yt:{vid}",
                    title=f"[{name}] " + re.sub(r"\s+", " ", e.findtext("a:title", "", ns) or "").strip(),
                    url=f"https://www.youtube.com/watch?v={vid}",
                    published=(e.findtext("a:published", "", ns) or "")[:19],
                )
            )
    if errors and not out:
        raise SkipSource("YouTube 不可达（本机网络）：" + "; ".join(errors[:3]))
    return out


def bilibili_space(cfg: dict) -> list[Item]:
    """UP 主最新投稿。api.bilibili.com 有风控（412），需 UA + Referer + 退避重试。"""
    uids = cfg.get("uids") or []
    limit = int(cfg.get("limit_per_user", 5))
    out: list[Item] = []
    for uid in uids:
        uid = str(uid)
        url = (
            "https://api.bilibili.com/x/space/arc/search"
            f"?mid={uid}&ps={limit}&pn=1&order=pubdate&jsonp=jsonp"
        )
        try:
            r = requests.get(
                url,
                timeout=15,
                headers={"User-Agent": UA, "Referer": f"https://space.bilibili.com/{uid}/video"},
            )
            payload = r.json()
        except Exception as e:
            out.append(Item(id=f"bili-err:{uid}:{int(datetime.now().timestamp())}", title=f"[Bilibili {uid}] 抓取失败：{type(e).__name__}", url=f"https://space.bilibili.com/{uid}/video"))
            continue
        if payload.get("code") != 0:
            raise SkipSource(f"Bilibili 接口风控 code={payload.get('code')}，请用浏览器源")
        vlist = (((payload.get("data") or {}).get("list") or {}).get("vlist") or [])
        author = ((payload.get("data") or {}).get("list") or {}).get("vlist") and "" or ""
        for v in vlist:
            created = v.get("created") or 0
            out.append(
                Item(
                    id=f"bili:{v.get('bvid')}",
                    title=f"[{v.get('author') or uid}] {v.get('title')}",
                    url=f"https://www.bilibili.com/video/{v.get('bvid')}",
                    published=datetime.fromtimestamp(created, timezone.utc).strftime("%Y-%m-%d %H:%M") if created else "",
                    summary=v.get("description", "")[:120],
                )
            )
    return out


import re  # noqa: E402  (used above in youtube_rss)

# bilibili 的 api 已整体风控（code=-799），实际抓取走 browser_sources
REGISTRY = {"youtube": youtube_rss}
