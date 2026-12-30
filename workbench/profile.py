"""Render the account handbook locally. Only expose explicitly linked reference documents."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote, urlsplit
import os
import re

from markdown_it import MarkdownIt

LAB = Path(os.getenv("NEWSAI_PRODUCTLAB", Path.home() / "ProductLab"))
DOCS = ("内容产品策略.md", "研究路线.md", "制作与发布手册.md", "首月试运行.md")
LOGO = "assets/avatars/product-lab-d3-pl.png"


def source(account):
    if account.get("markdown"):
        return account["markdown"]
    doc = LAB / "账号展示与视觉规范.md"
    if account["name"].startswith("ProdLab") and doc.is_file():
        return doc.read_text(encoding="utf8")
    return f"""# {account["name"]}

| 字段 | 用法 |
|---|---|
| 完整展示名 | {account["name"]} |
| 作者人设 | {account["persona"]} |
| 目标读者 | {account["audience"]} |
| 写作风格 | {account["tone"]} |
"""


def snapshot(account):
    md = source(account)
    fields = dict(account, markdown=md)
    for line in md.splitlines():
        cells = line.strip().strip("|").split("|")
        if len(cells) != 2:
            continue
        field = {
            "完整展示名": "name",
            "作者人设": "persona",
            "对内定位": "audience",
            "目标读者": "audience",
            "写作风格": "tone",
        }.get(cells[0].strip())
        if field:
            value = (
                re.split(r"[。；]", cells[1].strip("* "))[0].strip("* ")
                if field == "name"
                else cells[1].strip()
            )
            if value:
                fields[field] = value[:2000]
    return fields


@lru_cache(maxsize=12)
def render(md):
    parser = MarkdownIt("commonmark", {"html": False, "maxNesting": 32}).enable("table")
    tokens = parser.parse(md)
    for block in tokens:
        for item in block.children or []:
            if item.type == "link_open":
                href = item.attrGet("href") or ""
                local = unquote(href)
                if local == LOGO:
                    href = "/prodlab.png"
                elif local in DOCS:
                    href = f"/api/guide/{DOCS.index(local)}"
                elif not re.match(r"^https?://", href, re.I):
                    item.attrs = {}
                    continue
                item.attrSet("href", href)
                item.attrSet("target", "_blank")
                item.attrSet("rel", "noopener noreferrer")
            if item.type == "image":
                if unquote(item.attrGet("src") or "") == LOGO:
                    item.attrSet("src", "/prodlab.png")
                else:
                    item.type = "text"
                    item.attrs = {}
                    item.children = []
    return {
        "markdown": md,
        "html": parser.renderer.render(tokens, parser.options, {}),
        "version": sha256(md.encode()).hexdigest(),
    }


def visual(account):
    """Map named roles in the handbook to validated renderer inputs."""
    md = account.get("markdown", "")
    defaults = ["#F3F0E5", "#1B1B1A", "#E7231D"]
    line = next((s for s in md.splitlines() if "颜色" in s and "#" in s), "")
    palette = re.findall(r"#[0-9a-fA-F]{6}\b", line)
    result = {}
    for i, (role, key) in enumerate(
        [("背景色", "paper"), ("正文色", "ink"), ("强调色", "accent")]
    ):
        override = re.search(
            role + r"\s*[:：]\s*" + chr(96) + r"?(#[a-fA-F0-9]{6})\b", md
        )
        result[key] = (
            override[1]
            if override
            else palette[i]
            if len(palette) == 3
            else defaults[i]
        )
    size = re.search(
        r"(?:画布|封面尺寸)[^0-9\n]{0,15}(\d{3,4})\s*[×xX*]\s*(\d{3,4})", md
    )
    w, h = map(int, size.groups()) if size else (1080, 1440)
    if not (480 <= w <= 2400 and 480 <= h <= 3200 and 0.5 <= w / h <= 2):
        w, h = 1080, 1440
    result.update(
        width=w,
        height=h,
        cut=not bool(re.search("无切角|取消切角|不使用切角", md)),
        logo=account.get("name", "").startswith("ProdLab")
        and not re.search("隐藏头像|不显示头像", md),
    )
    return result


def model_info():
    try:
        host = urlsplit(os.getenv("LLM_BASE_URL", "")).hostname
    except ValueError:
        host = None
    return dict(
        host=host,
        model=os.getenv("LLM_MODEL", ""),
        configured=bool(os.getenv("LLM_API_KEY", "").strip()),
    )
