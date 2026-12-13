#!/usr/bin/env python3
"""feed-watch 主入口。

  python -m watch.main                      # 抓取所有启用的源，生成日报并存 vault
  python -m watch.main --dry-run            # 只打印，不写 state / 不发邮件
  python -m watch.main --only hn,arxiv      # 只跑指定源
  python -m watch.main --no-mail            # 不发送邮件
  python -m watch.main --list               # 列出源与上次数量

日报写到 <vault>/notes/订阅更新日报-YYYY-MM-DD.md（可用 --out 覆盖）。
"""
from __future__ import annotations

import argparse
import os
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from watch import render as render_mod  # noqa: E402
from watch.state import State  # noqa: E402
from watch.sources import SkipSource  # noqa: E402
from watch.sources import browser_sources, http_sources, video_sources  # noqa: E402

REGISTRY: dict = {}
for reg in (http_sources.REGISTRY, video_sources.REGISTRY, browser_sources.REGISTRY):
    REGISTRY.update(reg)

NEEDS_BROWSER = set(browser_sources.REGISTRY)


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "sources.yml"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--no-mail", action="store_true")
    ap.add_argument("--out", default="")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    cfg = load_config(Path(args.config))
    settings = cfg.get("settings", {})
    state = State(ROOT / "data" / "state.db")
    today = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")
    only = {s.strip() for s in args.only.split(",") if s.strip()}

    if args.list:
        for name in cfg.get("sources", {}):
            print(f"{name:14s} 已见 {state.count(name)} 条")
        state.close()
        return 0

    groups: dict[str, list] = {}
    skipped: dict[str, str] = {}
    stats: dict[str, int] = {}

    for name, scfg in (cfg.get("sources") or {}).items():
        if only and name not in only:
            continue
        if not (scfg or {}).get("enabled", True):
            continue
        fn = REGISTRY.get(name)
        if not fn:
            skipped[name] = "未实现"
            continue
        try:
            items = fn(scfg)
        except SkipSource as e:
            skipped[name] = str(e)[:60]
            print(f"[skip] {name}: {e}", file=sys.stderr)
            continue
        except Exception as e:
            skipped[name] = f"抓取异常 {type(e).__name__}"
            print(f"[fail] {name}: {e}", file=sys.stderr)
            if os.environ.get("FEED_WATCH_DEBUG"):
                traceback.print_exc()
            continue

        fresh = []
        for it in items:
            key = it.id
            if state.is_new(key):
                fresh.append(it)
                if not args.dry_run:
                    state.mark(key, name, it.title, it.url, it.published, today)
        if fresh:
            groups[name] = fresh
        stats[name] = len(items)
        print(f"[ok] {name}: {len(items)} 条，其中新增 {len(fresh)}")

    if not args.dry_run:
        state.commit()
    for name in (cfg.get("sources") or {}):
        stats.setdefault(name, state.count(name))

    md = render_mod.render(today, groups, skipped, stats)
    out_path = Path(args.out or os.environ.get("FEED_WATCH_OUT") or (Path(settings.get("vault_notes", ".")) / f"订阅更新日报-{today}.md"))
    if str(out_path) and out_path.parent != Path("."):
        out_path.parent.mkdir(parents=True, exist_ok=True)
    if args.dry_run:
        print("\n" + md)
    else:
        out_path.write_text(md, encoding="utf-8")
        (ROOT / "reports").mkdir(exist_ok=True)
        (ROOT / "reports" / f"{today}.md").write_text(md, encoding="utf-8")
        print(f"[out] {out_path}")

    total_new = sum(len(v) for v in groups.values())
    if not args.no_mail and not args.dry_run and total_new:
        from watch import mail

        if mail.enabled():
            subject = f"[订阅更新] {today} · {total_new} 条新增"
            try:
                mail.send(subject, md)
                print("[mail] sent")
            except Exception as e:
                print(f"[mail] failed: {e}", file=sys.stderr)
        else:
            print("[mail] skipped: SMTP_USER/SMTP_PASS 未设置", file=sys.stderr)

    state.close()
    return 0 if groups or not skipped else 1


if __name__ == "__main__":
    raise SystemExit(main())
