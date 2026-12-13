"""把新增条目渲染成 Markdown 日报（中英混排、按源分组、每条一行含链接）。"""
from __future__ import annotations

SOURCE_LABEL = {
    "hn": "Hacker News（AI 热帖）",
    "github": "GitHub（新晋 AI 仓库）",
    "arxiv": "arXiv（cs.AI / cs.CL / cs.LG）",
    "huggingface": "Hugging Face Daily Papers",
    "producthunt": "Product Hunt（海外新品）",
    "youtube": "YouTube（频道新视频）",
    "bilibili": "Bilibili（UP 主新投稿）",
    "x": "X / Twitter",
    "weibo": "微博",
    "xiaohongshu": "小红书",
}


def render(date: str, groups: dict[str, list], skipped: dict[str, str], stats: dict[str, int]) -> str:
    total = sum(len(v) for v in groups.values())
    out = [f"# 订阅更新日报 · {date}", ""]
    out.append(f"**新增 {total} 条**，覆盖 {len(groups)} 个源。" + (f"　未覆盖：" + "、".join(f"{SOURCE_LABEL.get(k, k)}（{v}）" for k, v in skipped.items()) if skipped else ""))
    out.append("")

    if not total:
        out += ["今天没有新条目（各源均已比对上期状态）。", ""]
    for src, items in groups.items():
        if not items:
            continue
        out.append(f"## {SOURCE_LABEL.get(src, src)}（{len(items)}）")
        out.append("")
        for it in items:
            when = f" · {it.published}" if it.published else ""
            meta = f" · {it.summary}" if it.summary else ""
            out.append(f"- [{it.title}]({it.url}){when}{meta}")
        out.append("")

    out.append("---")
    out.append(
        "累计跟踪：" + " · ".join(f"{SOURCE_LABEL.get(k, k)} {n}" for k, n in stats.items())
    )
    out.append("")
    out.append("> 由 `code/feed-watch` 生成；状态存 `data/state.db`（只报新增）。")
    return "\n".join(out) + "\n"
