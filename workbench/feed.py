"""Refresh public technology feeds without invoking metered model APIs."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta, datetime
from email.utils import parsedate_to_datetime
import re
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

import httpx
from . import engine
from .transport import system_proxy


def github():
    url = "https://api.github.com/search/repositories"
    r = httpx.get(
        url,
        proxy=system_proxy(url),
        params={
            "q": f"topic:ai created:>={date.today() - timedelta(days=3)}",
            "sort": "stars",
            "per_page": 10,
        },
        timeout=12,
    )
    r.raise_for_status()
    return [
        dict(
            title=x["full_name"] + " · " + (x["description"] or "")[:130],
            source="GitHub",
            url=x["html_url"],
            score=x["stargazers_count"],
            date=x["created_at"][:10],
            summary=(x["description"] or "")[:600],
        )
        for x in r.json()["items"]
    ]


def news():
    url = "https://www.ithome.com/rss/"
    r = httpx.get(url, proxy=system_proxy(url), timeout=12)
    r.raise_for_status()
    rows = []
    for item in ET.fromstring(r.content).findall(".//item"):
        title = item.findtext("title", "")
        if not re.search(
            r"AI|大模型|智能|机器人|芯片|开源|软件|Agent|人工智能|模型|推理|谷歌|苹果|微软|算力|英伟达",
            title,
            re.I,
        ):
            continue
        if re.search("国补|京东|优惠券|到手价", title):
            continue
        dt = parsedate_to_datetime(item.findtext("pubDate")).astimezone().date()
        rows.append(
            dict(
                title=title,
                url=item.findtext("link"),
                source="IT之家",
                date=dt.isoformat(),
                summary=re.sub("<[^>]*>", "", item.findtext("description", ""))[:600],
            )
        )
    return rows[:14]


def refresh():
    sources = {"IT之家": news, "GitHub": github, "Hacker News": engine.fetch_trends}
    rows, errors, seen = [], [], set()
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = {name: pool.submit(fn) for name, fn in sources.items()}
        for name, task in tasks.items():
            before = len(rows)
            try:
                for row in task.result():
                    u = urlsplit(row["url"])
                    key = (u.netloc.lower(), u.path.rstrip("/"), u.query)
                    days = (date.today() - date.fromisoformat(row["date"])).days
                    if (
                        not u.hostname
                        or u.scheme not in ("http", "https")
                        or key in seen
                        or not 0 <= days <= 3
                    ):
                        continue
                    seen.add(key)
                    rows.append(row)
            except Exception:
                pass
            if len(rows) == before:
                errors.append(name)
    rows.sort(key=lambda r: r["date"], reverse=True)
    return rows, dict(
        updated=datetime.now().isoformat(timespec="seconds"), errors=errors
    )
