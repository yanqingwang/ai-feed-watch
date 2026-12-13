"""邮件推送：把日报 Markdown 转干净 HTML 发出（复用 hr_trends 的 SMTP 约定）。"""
from __future__ import annotations

import os
import re
import smtplib
import ssl
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate


def enabled() -> bool:
    return bool(os.environ.get("SMTP_PASS") and os.environ.get("SMTP_USER"))


def _html(md_text: str) -> str:
    try:
        import markdown

        body = markdown.markdown(md_text, extensions=["tables", "fenced_code"])
    except Exception:
        body = "<pre>" + md_text.replace("<", "&lt;") + "</pre>"
    return (
        '<div style="font-family:-apple-system,\'Segoe UI\',\'PingFang SC\',sans-serif;'
        'max-width:720px;margin:0 auto;color:#222;line-height:1.65;">'
        "<style>a{color:#2563eb}li{margin:4px 0}hr{border:none;border-top:1px solid #eee}</style>"
        f"{body}<hr><small>feed-watch 订阅日报 · 自动发送</small></div>"
    )


def send(subject: str, md_text: str) -> None:
    host = os.environ.get("SMTP_HOST") or "smtp.qq.com"
    port = int(os.environ.get("SMTP_PORT") or 465)
    user = os.environ["SMTP_USER"]
    pwd = os.environ["SMTP_PASS"]
    from_addr = os.environ.get("MAIL_FROM", user)
    to = [x.strip() for x in (os.environ.get("MAIL_TO") or user).split(",") if x.strip()]

    msg = MIMEMultipart("alternative")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = formataddr((str(Header("订阅雷达", "utf-8")), from_addr))
    msg["To"] = ", ".join(to)
    msg["Date"] = formatdate()
    msg.attach(MIMEText(md_text, "plain", "utf-8"))
    msg.attach(MIMEText(_html(md_text), "html", "utf-8"))

    ctx = ssl.create_default_context()
    server = smtplib.SMTP_SSL(host, port, context=ctx, timeout=30) if port == 465 else smtplib.SMTP(host, port, timeout=30)
    try:
        if port != 465:
            server.starttls(context=ctx)
        server.login(user, pwd)
        server.sendmail(from_addr, to, msg.as_string())
    finally:
        try:
            server.quit()
        except Exception:
            pass
