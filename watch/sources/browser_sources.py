"""需要登录态/浏览器的源：X、微博、小红书。

它们通过 **ego-browser**（本机已登录的 chrome-automation 配置）在后台跑一段脚本抓取，
返回 JSON 再交给主流程。云端 runner 没有你的登录态，因此在 GitHub Actions 里这些源会
自动 SkipSource，并写进日报的「未覆盖」说明。

配置里每个源可以给 `browser: false` 关闭；`profile` 指定浏览器配置目录。
"""
from __future__ import annotations

import json
import os
import sys
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone

from . import Item, SkipSource

EGO = shutil.which("ego-browser") or os.path.expanduser("~/.local/bin/ego-browser")

# 各平台的抓取脚本：在页面上下文里跑，返回 [{id,title,url,published,summary}]
SCRIPTS = {
    "bilibili": r"""
(() => {
  const out = [];
  document.querySelectorAll('.bili-video-card, .small-item, .video-item').forEach(card => {
    const a = card.querySelector('a[href*="/video/BV"]');
    const title = card.querySelector('.bili-video-card__info--tit, h3, .title');
    if (!a) return;
    const href = a.getAttribute('href') || '';
    const bv = (href.match(/BV[0-9A-Za-z]+/) || [])[0];
    if (!bv) return;
    out.push({
      id: bv,
      title: ((title ? title.innerText : '') || card.innerText || a.getAttribute('title') || '').replace(/\s+/g, ' ').trim().slice(0, 200),
      url: 'https://www.bilibili.com/video/' + bv,
      published: ''
    });
  });
  return out;
})()
""",
    "x": r"""
(() => {
  const out = [];
  document.querySelectorAll('article[data-testid="tweet"]').forEach(a => {
    const link = a.querySelector('a[href*="/status/"]');
    const txt = a.querySelector('[data-testid="tweetText"]');
    const time = a.querySelector('time');
    if (!link) return;
    out.push({
      id: (link.getAttribute('href') || '').split('/status/')[1] || String(out.length),
      title: (txt ? txt.innerText : '').replace(/\s+/g, ' ').slice(0, 300) || '(图片/视频)',
      url: 'https://x.com' + link.getAttribute('href'),
      published: time ? (time.getAttribute('datetime') || '') : ''
    });
  });
  return out;
})()
""",
    "weibo": r"""
(() => {
  const out = [];
  document.querySelectorAll('.card-wrap, .card9, article').forEach(card => {
    const who = card.querySelector('.m-text-cut, .info .name, .nm');
    const txt = card.querySelector('.weibo-text, .txt, p');
    const a = card.querySelector('a[href*="/status/"], a[href*="/detail/"]');
    if (!txt) return;
    out.push({
      id: (a ? a.getAttribute('href') : '') || String(out.length) + ':' + (card.innerText || '').slice(0, 40),
      title: ((who ? who.innerText + '：' : '') + (txt.innerText || '')).replace(/\s+/g, ' ').slice(0, 300),
      url: a ? new URL(a.getAttribute('href'), location.origin).href : location.href,
      published: ''
    });
  });
  return out;
})()
""",
    "xiaohongshu": r"""
(() => {
  const out = [];
  document.querySelectorAll('section.note-item, .note-item, a[href*="/explore/"]').forEach(el => {
    const a = el.matches && el.matches('a[href*="/explore/"]') ? el : el.querySelector('a[href*="/explore/"]');
    const title = el.querySelector('.title, .footer .title, span') ;
    if (!a) return;
    out.push({
      id: (a.getAttribute('href') || '').split('?')[0].split('/').pop() || String(out.length),
      title: ((title ? title.innerText : '') || a.innerText || '').replace(/\s+/g, ' ').slice(0, 200),
      url: new URL(a.getAttribute('href'), location.origin).href,
      published: ''
    });
  });
  return out;
})()
""",
}

URLS = {
    "bilibili": "https://space.bilibili.com/{uid}/video",
    "x": "https://x.com/{handle}",
    "weibo": "https://m.weibo.cn/u/{uid}",
    "xiaohongshu": "https://www.xiaohongshu.com/user/profile/{uid}",
}


def _run_ego(platform: str, target: str) -> list[dict]:
    if not EGO:
        raise SkipSource("未找到 ego-browser，浏览器源不可用")
    url = URLS[platform].format(**{("handle" if platform == "x" else ("uid")): target})
    script = SCRIPTS[platform]
    program = f"""
const task = await createTaskSpace({json.dumps('feed-watch')} + ' ' + {json.dumps(platform)} + ' ' + {json.dumps(str(target))} + ' ' + Date.now());
const page = task.page('p1');
await page.goto({json.dumps(url)}, {{ timeout: 45000 }});
await page.waitForTimeout ? await page.waitForTimeout(2500) : new Promise(r => setTimeout(r, 2500));
const items = await page.evaluate({json.dumps(script)});
console.log('__ITEMS_START__' + JSON.stringify(items || []) + '__ITEMS_END__');
"""
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as fh:
        fh.write(program)
        path = fh.name
    try:
        r = subprocess.run([EGO, "nodejs"], stdin=open(path), capture_output=True, text=True, timeout=180)
        import re as _re

        # ego-browser 把 console.log 写到 stderr，两路都要找
        combined = r.stdout + "\n" + r.stderr
        m = _re.search(r"__ITEMS_START__(.*?)__ITEMS_END__", combined, _re.S)
        if m:
            return json.loads(m.group(1))
        print(f"[browser:{platform}] {(r.stderr or r.stdout)[-400:]}", file=sys.stderr)
        raise SkipSource(f"{platform} 不可达或需要登录（本机浏览器没拿到内容）")
    finally:
        os.unlink(path)


def bilibili_videos(cfg: dict) -> list[Item]:
    out = []
    limit = int(cfg.get("limit_per_user", 6))
    for u in cfg.get("uids") or []:
        uid = u.get("uid") if isinstance(u, dict) else u
        for raw in _run_ego("bilibili", str(uid))[:limit]:
            out.append(Item(id=f"bili:{raw.get('id')}", title=raw.get("title", ""), url=raw.get("url", ""), published=raw.get("published", "")))
    return out


def x_timeline(cfg: dict) -> list[Item]:
    handles = cfg.get("handles") or []
    out = []
    limit = int(cfg.get("limit_per_handle", 8))
    for h in handles:
        handle = h.get("handle") if isinstance(h, dict) else h
        for raw in _run_ego("x", str(handle).lstrip("@"))[:limit]:
            out.append(Item(id=f"x:{raw.get('id')}", title=raw.get("title", ""), url=raw.get("url", ""), published=raw.get("published", "")))
    return out


def weibo_timeline(cfg: dict) -> list[Item]:
    out = []
    for u in cfg.get("uids") or []:
        uid = u.get("uid") if isinstance(u, dict) else u
        for raw in _run_ego("weibo", str(uid)):
            out.append(Item(id=f"wb:{raw.get('id')}", title=raw.get("title", ""), url=raw.get("url", ""), published=raw.get("published", "")))
    return out


def xhs_timeline(cfg: dict) -> list[Item]:
    out = []
    for u in cfg.get("uids") or []:
        uid = u.get("uid") if isinstance(u, dict) else u
        for raw in _run_ego("xiaohongshu", str(uid)):
            out.append(Item(id=f"xhs:{raw.get('id')}", title=raw.get("title", ""), url=raw.get("url", ""), published=raw.get("published", "")))
    return out


REGISTRY = {"bilibili": bilibili_videos, "x": x_timeline, "weibo": weibo_timeline, "xiaohongshu": xhs_timeline}
