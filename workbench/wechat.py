"""Produce a portable article from saved assets without fetching remote media."""

import io
import re
import zipfile
from urllib.parse import quote


def clean(text):
    return re.sub(r"[\[\]<>\\]", "", " ".join(str(text or "").split()))


def link(url):
    return quote(url, safe="/:?=&%#@+-") if re.match(r"^https?://", url or "") else ""


def export(j, files, base=""):
    assets = {}
    body = ["# " + clean(j.get("topic") or j["title"])]
    refs = j.get("references", [])

    sources = {}

    def cite(match):
        num = int(match[1])
        if 1 <= num <= len(refs):
            url = link(refs[num - 1].get("url"))
            if url:
                sources[num] = url
                return f"[{num}]({url})"
        return match[0]

    def image(url, alt):
        if not url:
            return
        if not re.fullmatch(r"/media/[\w.-]+\.(?:png|jpe?g|svg|webp)", url, re.I):
            raise ValueError("配图路径无效")
        file = files / url[7:]
        if not file.is_file() or file.resolve().parent != files.resolve():
            raise ValueError("缺少配图文件，请核对素材")
        name = "images/" + file.name
        assets[name] = file
        body.append(f"![{clean(alt)}]({base + url if base else name})")

    image(j.get("wechat_cover") or j.get("poster"), "封面")
    lines = [line.strip() for line in j["article"].splitlines() if line.strip()]
    for n, line in enumerate(lines, 1):
        body.append(
            re.sub(r"\[(\d+)\]", cite, line.replace("<", "&lt;").replace(">", "&gt;"))
        )
        for r in j.get("illustrations", []):
            if r.get("paragraph") != n or not r.get("url"):
                continue
            image(r["url"], r.get("alt") or r.get("kind"))
            src = link(r.get("origin")) or link(r.get("source"))
            if src:
                body.append(f"[图片出处]({src})")

    if sources:
        body.append("## 参考资料")
        for num, url in sources.items():
            title = clean(refs[num - 1].get("title")) or url
            body.append(f"- {num} · [{title}]({url})")
    text = "\n\n".join(body) + "\n"
    if base:
        return text.encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("article.md", text)
        for name, file in assets.items():
            archive.write(file, name)
    return buffer.getvalue()
