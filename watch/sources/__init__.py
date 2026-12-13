"""数据源适配器：每个模块暴露 fetch(cfg) -> list[Item]，或标明需要浏览器/云端。"""
from dataclasses import dataclass, field


@dataclass
class Item:
    id: str
    title: str
    url: str
    published: str = ""
    summary: str = ""
    extra: dict = field(default_factory=dict)


class SkipSource(Exception):
    """本机不可用（被墙 / 需登录 / 需浏览器）——跳过而不是失败。"""
