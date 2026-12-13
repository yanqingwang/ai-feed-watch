# feed-watch · 多平台订阅雷达

盯住几个「AI 信息密度高」的平台与账号：有新内容就汇总成一份 Markdown 日报，写进 Obsidian，同时发邮件。

## 实测可用矩阵（2026-12，本机网络）

| 源 | 方式 | 本机 | 云端 runner | 说明 |
|---|---|---|---|---|
| Hacker News | Algolia API | ✅ | ✅ | 多关键词合并去重，按 points 阈值过滤 |
| GitHub | Search API | ✅ | ✅ | 近 N 天新建、star 超阈值的 AI 仓库（近似 trending） |
| arXiv | Atom API | ✅ | ✅ | cs.AI / cs.CL / cs.LG 最新提交 |
| Hugging Face | `hf-mirror.com` 镜像 | ✅ | ✅（或官方域名） | Daily Papers |
| Product Hunt | 官方 Atom feed | ✅ | ✅ | 海外新品，AI 占比高 |
| YouTube | 频道 RSS | ❌ 被墙 | ✅ | 本机 `ERR_CONNECTION_RESET`，云端正常 |
| Bilibili | 浏览器（ego-browser） | ✅ | ❌ 无登录态 | API 已整体风控 `code=-799` |
| X / Twitter | 浏览器 | ❌ 超时 | ❌/需 cookie | 本机不可达；云端需注入登录 cookie |
| 微博 | 浏览器 | 需登录 | ❌ | 跳「访客系统」，需 cookie |
| 小红书 | 浏览器 | ✅ 可达，需登录才见内容 | ❌ | 同上 |

> 结论：**公开 API 源放云端跑（稳定、免登录）；浏览器源放本机跑（用你已登录的 `~/chrome-automation`）。**

## 用法

```bash
cd code/feed-watch
/Users/ross/Documents/WK/.venv/bin/python -m watch.main --list            # 看各源已跟踪数
/Users/ross/Documents/WK/.venv/bin/python -m watch.main --dry-run        # 只打印，不写状态、不发信
/Users/ross/Documents/WK/.venv/bin/python -m watch.main                  # 正式跑：写日报 + 发邮件
/Users/ross/Documents/WK/.venv/bin/python -m watch.main --only hn,arxiv  # 只跑指定源
/Users/ross/Documents/WK/.venv/bin/python -m watch.main --no-mail        # 不发送邮件
```

- 日报默认写到 `wk/notes/订阅更新日报-YYYY-MM-DD.md`（`settings.vault_notes` 可改），副本存 `reports/`。
- 去重状态在 `data/state.db`（SQLite），**只报新增**；删掉该文件等于重置基线。
- 邮件：环境变量 `SMTP_USER / SMTP_PASS / MAIL_TO`（可选 `SMTP_HOST`、`SMTP_PORT`，默认 QQ 465 SSL）。

## 配置 `sources.yml`

每个源一个开关 + 自己的参数；`enabled: false` 关闭。

```yaml
sources:
  hn:      { enabled: true, queries: ["AI","LLM","agent","GPT"], min_points: 30, days: 3, limit: 12 }
  github:  { enabled: true, days: 14, min_stars: 200, limit: 10 }
  arxiv:   { enabled: true, categories: [cs.AI, cs.CL, cs.LG], limit: 12 }
  huggingface: { enabled: true, mirror: https://hf-mirror.com, limit: 10 }
  producthunt: { enabled: true, limit: 8 }
  youtube: { enabled: true, channels: [{ id: "UC...", name: "OpenAI" }] }
  bilibili:{ enabled: true, uids: ["2"] }
  x:       { enabled: true, handles: ["OpenAI"] }
```

## 云端（GitHub Actions）

`daily.yml` 每天 UTC 00:30 跑一次：只依赖公开源的源会全部成功；`bilibili/x/weibo/xiaohongshu` 会自动跳过并写进日报「未覆盖」。

需要在仓库 Secrets 里配：`SMTP_USER`、`SMTP_PASS`、`MAIL_TO`（可选 `SMTP_HOST`/`SMTP_PORT`）。

想覆盖 X/YouTube：YouTube 云端直接可用（改 `youtube.enabled: true`）；X 需要把浏览器登录 cookie 注入（隐私风险高，默认不做）。

## 目录

```
watch/main.py         入口：抓取 → 去重 → 渲染 → 落盘 → 发信
watch/state.py        SQLite 去重
watch/render.py       Markdown 日报
watch/mail.py         SMTP 发送（HTML + 纯文本）
watch/sources/http_sources.py     HN / GitHub / arXiv / HF / Product Hunt
watch/sources/video_sources.py    YouTube RSS
watch/sources/browser_sources.py  Bilibili / X / 微博 / 小红书（ego-browser）
sources.yml           订阅配置
data/state.db         去重状态（git 忽略）
reports/              日报副本
```
