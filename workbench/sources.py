"""Static public article extraction shared with the reporting desk."""

import json
import re
import os
import time
from html.parser import HTMLParser
from urllib.parse import urlsplit

from . import art


class Article(HTMLParser):
    blocks = {
        "p",
        "h1",
        "h2",
        "h3",
        "h4",
        "li",
        "blockquote",
        "figcaption",
        "pre",
        "tr",
    }
    skip = {
        "style",
        "script",
        "noscript",
        "form",
        "button",
        "nav",
        "footer",
        "aside",
        "svg",
        "template",
        "audio",
        "video",
    }

    def __init__(self):
        super().__init__()
        self.hidden = []
        self.regions = []
        self.text = []
        self.sections = [[], [], []]
        self.capture = False

    def flush(self):
        line = " ".join("".join(self.text).split())
        if (
            line
            and self.capture
            and not re.search(
                r"Copyright ©|版权所有|公网安备|ICP备|原创声明：|如有侵权|ICP备|All Rights Reserved",
                line,
                re.I,
            )
        ):
            self.sections[max(self.regions, default=0)].append(line)
        self.text.clear()

    def handle_starttag(self, tag, attrs):
        if tag in self.skip:
            self.hidden.append(tag)
        if self.hidden:
            return
        if tag in ("main", "article"):
            self.regions.append(2 if tag == "article" else 1)
        if tag in self.blocks:
            self.flush()
            self.capture = True
        if tag in ("br", "td", "th"):
            self.text.append(" ")

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
            return
        if tag in self.blocks:
            self.flush()
            self.capture = False
        if tag in ("main", "article") and self.regions:
            self.regions.pop()

    def handle_data(self, data):
        if self.capture and not self.hidden:
            self.text.append(data)

    def extract(self):
        self.flush()
        for tier in (2, 1, 0):
            lines = dict.fromkeys(
                line for section in self.sections[tier:] for line in section
            )
            prose = "\n".join(lines)
            if len(prose) >= 150 and any(len(line) >= 50 for line in lines):
                return prose[:48000]
        raise ValueError("网页正文不足")


def _community(html, article_id):
    # Public SSR data only. Never run page code or inspect unrelated props.
    match = re.search(
        r'<script\b[^>]*\bid="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S
    )
    if match:
        try:
            entries = json.loads(match.group(1))["props"]["pageProps"]["fallback"]
            for value in entries.values():
                if not isinstance(value, dict):
                    continue
                info = value.get("articleInfo")
                if isinstance(info, dict) and str(info.get("articleId")) == article_id:
                    body = info.get("content")
                    if isinstance(body, str) and len(body.strip()) >= 150:
                        return body.strip()[:48000]
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            pass
    raise ValueError("腾讯云未取得可核对的文章正文")


def read(url: str) -> str:
    if os.getenv("NEWSAI_OFFLINE") == "1":
        raise ValueError("离线模式")
    start = time.monotonic()
    landing, mime, body = art._get(url, start + 10)
    if mime not in {"text/html", "application/xhtml+xml"}:
        raise ValueError("没有可用 HTML 正文")
    html = body.decode("utf8", "replace")
    target = urlsplit(landing)
    article = re.fullmatch(r"/developer/article/(\d+)/?", target.path)
    if target.hostname in {"cloud.tencent.com.cn", "cloud.tencent.com"} and article:
        prose = _community(html, article[1])
    else:
        parser = Article()
        parser.feed(html)
        parser.close()
        prose = parser.extract()
    if time.monotonic() > start + 12:
        raise TimeoutError(urlsplit(landing).hostname)
    return prose
