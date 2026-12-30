"""Time-bounded discovery across public APIs and indexed first-party sources."""

from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, date, timedelta, timezone
import os, re
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
import httpx
from . import services, engine
from .transport import system_proxy

TZ = timezone(timedelta(hours=8))
GROUPS = [
    "Hacker News",
    "GitHub",
    "Reddit",
    "X",
    "arXiv",
    "机构官网",
    "研究员",
    "科技媒体",
    "全网",
]
PRESS = {
    "量子位": "qbitai.com",
    "机器之心": "jiqizhixin.com",
    "爱范儿": "ifanr.com",
    "晚点": "latepost.com",
    "The Verge": "theverge.com",
    "TechCrunch": "techcrunch.com",
}
LABS = {
    "OpenAI": "openai.com",
    "Anthropic": "anthropic.com",
    "Grok / xAI": "x.ai",
    "SpaceX": "spacex.com",
    "Meta AI / Muse": "meta.ai",
    "Kimi": "kimi.com",
    "MiniMax": "minimax.io",
    "GLM": "z.ai",
    "ByteDance Seed": "seed.bytedance.com",
    "Meta Research": "research.meta.ai",
}
OFFICIAL = (
    "OpenAI AnthropicAI xai grok SpaceX AIatMeta Kimi_Moonshot MiniMax_AI Zai_org"
)
PEOPLE = "gdb sama jakubmpachocki karpathy ylecun demishassabis drfeifei DarioAmodei AmandaAskell"
TOPICS = {
    "agent": ["agent", "智能体", "代理助手"],
    "世界模型": ["world model", "world models", "seedworld", "世界模型"],
    "具身智能": [
        "embodied AI",
        "embodied intelligence",
        "robot learning",
        "具身智能",
        "人形机器人",
    ],
    "大语言模型": ["large language model", "LLM", "大语言模型"],
    "智能体": ["AI agent", "agentic", "智能体"],
}
AI = re.compile(
    r"\b(ai|llms?|gpt\w*|agents?|agentic|machine learning|models?|openai|anthropic|claude|grok|gemini|muse|grm|glm|kimi|minimax|deepseek|robotics|multimodal|inference|transformers?|reasoning|xai|diffusion)\b|人工智能|模型|智能体|多模态|机器人|推理|生成式|具身|大语言|算力|智能助手|智能硬件|AI功能",
    re.I,
)
DEFAULTS = dict(
    groups=GROUPS,
    official=OFFICIAL,
    people=PEOPLE,
    labs=list(LABS),
    keywords="AI 产品、AI 技术、AI 功能、GRM",
)


def today():
    return datetime.now(TZ).date()


def spec(p):
    a = date.fromisoformat(p["start"])
    b = date.fromisoformat(p["end"])
    if not a <= b <= today():
        raise ValueError("日期范围无效")
    groups = p.get("groups", GROUPS)
    if (
        not isinstance(groups, list)
        or not groups
        or any(x not in GROUPS for x in groups)
    ):
        raise ValueError("请选择信源")
    result = dict(
        start=a.isoformat(), end=b.isoformat(), groups=list(dict.fromkeys(groups))
    )
    for key in ("official", "people"):
        names = re.split(
            r"[\s,，]+", p.get(key, DEFAULTS[key]).replace("@", "").strip()
        )
        if len(names) > 30 or any(
            not re.fullmatch(r"[A-Za-z0-9_]{1,15}", n) for n in names if n
        ):
            raise ValueError("请输入有效的 X 账号")
        result[key] = " ".join(names)
    topic = p.get("topic", "").strip()
    if len(topic) > 90:
        raise ValueError("主题过长")
    result["topic"] = topic
    return result


def bounds(s):
    a, b = [datetime.fromisoformat(s[x]).replace(tzinfo=TZ) for x in ("start", "end")]
    return a, b + timedelta(days=1)


def dt(iso):
    return (
        datetime.fromisoformat(iso.replace("Z", "+00:00"))
        .astimezone(TZ)
        .date()
        .isoformat()
    )


def get(url, params, headers=None):
    r = httpx.get(
        url, params=params, headers=headers, proxy=system_proxy(url), timeout=16
    )
    r.raise_for_status()
    return r


def row(title, url, day, summary="", **kw):
    return dict(
        title=" ".join((title or "").split())[:235],
        url=url,
        date=day,
        summary=" ".join((summary or "").split())[:560],
        **kw,
    )


def hn(s, term):
    a, b = bounds(s)
    params = dict(
        tags="story",
        query=term or "AI",
        hitsPerPage=65,
        numericFilters=f"created_at_i>={int(a.timestamp())},created_at_i<{int(b.timestamp())}",
    )
    items = get("https://hn.algolia.com/api/v1/search", params).json()["hits"]
    return [
        row(
            x["title"],
            x.get("url") or "https://news.ycombinator.com/item?id=" + x["objectID"],
            dt(x["created_at"]),
            services.plain(x.get("story_text")),
            score=x.get("points"),
        )
        for x in items
    ]


def github(s, term):
    a, b = bounds(s)
    q = (
        f'"{term}" in:name,description' if term else "topic:ai"
    ) + f" created:{a.isoformat()}..{(b - timedelta(seconds=1)).isoformat()}"
    items = get(
        "https://api.github.com/search/repositories",
        dict(q=q, sort="stars", per_page=40),
    ).json()["items"]
    return [
        row(
            x["full_name"] + " · " + (x["description"] or ""),
            x["html_url"],
            dt(x["created_at"]),
            x["description"],
            score=x["stargazers_count"],
        )
        for x in items
    ]


def papers(s, term):
    a, b = bounds(s)
    start = a.astimezone(timezone.utc)
    end = (b - timedelta(minutes=1)).astimezone(timezone.utc)
    clause = (
        f'all:"{term}"'
        if term
        else "(cat:cs.AI OR cat:cs.CL OR cat:cs.CV OR cat:cs.RO)"
    )
    q = f"{clause} AND submittedDate:[{start:%Y%m%d%H%M} TO {end:%Y%m%d%H%M}]"
    data = get(
        "https://export.arxiv.org/api/query",
        dict(
            search_query=q,
            max_results=30,
            sortBy="submittedDate",
            sortOrder="descending",
        ),
    )
    rows = []
    for e in ET.fromstring(data.content).findall("{*}entry"):
        link = e.findtext("{*}id", "").replace("http:", "https:")
        if "/abs/" in link:
            rows.append(
                row(
                    e.findtext("{*}title"),
                    link,
                    dt(e.findtext("{*}published")),
                    e.findtext("{*}summary"),
                )
            )
    return rows


def reddit(s, term):
    a, b = bounds(s)
    q = term or "AI model OR AI agent"
    if token := os.getenv("REDDIT_ACCESS_TOKEN"):
        result = get(
            "https://oauth.reddit.com/search",
            dict(q=q, sort="new", limit=100, type="link"),
            {
                "Authorization": "Bearer " + token,
                "User-Agent": "NewsAI-local/4.2 (technology news reader)",
            },
        ).json()
        rows = []
        for post in result["data"]["children"]:
            item = post["data"]
            day = datetime.fromtimestamp(item["created_utc"], TZ)
            if a <= day < b:
                rows.append(
                    row(
                        item["title"],
                        "https://www.reddit.com" + item["permalink"],
                        day.date().isoformat(),
                        item.get("selftext", ""),
                    )
                )
        return rows
    data = get(
        "https://www.reddit.com/search.rss",
        dict(q=q, sort="new", limit=100),
        {"User-Agent": "NewsAI-local/4.2 (public RSS reader)"},
    )
    return [
        row(
            e.findtext("{*}title"),
            e.find("{*}link").get("href"),
            dt(e.findtext("{*}published") or e.findtext("{*}updated")),
        )
        for e in ET.fromstring(data.content).findall("{*}entry")
    ]


def web(s, q, domain=""):
    a, b = bounds(s)
    query = f"{'site:' + domain if domain else ''} {q} after:{a.date() - timedelta(days=1)} before:{b.date()}"
    rows = []
    for item in services.search(query.strip(), "deepseek"):
        host = urlsplit(item["url"]).hostname or ""
        if domain and not (host == domain or host.endswith("." + domain)):
            continue
        rows.append(
            row(
                item["title"],
                item["url"],
                item["date"],
                item["snippet"] + " " + item["summary"],
                publisher=item.get("source") or host,
            )
        )
    return rows


def social(s, term, field):
    names = s[field].split()
    if not names:
        return []
    token = os.getenv("X_BEARER_TOKEN")
    if not token:
        matches = web(
            s, (term or "AI research") + " (" + " OR ".join(names) + ")", "x.com"
        )
        return [
            m
            for m in matches
            if re.match(
                r"^/(" + "|".join(names) + r")/status/\d+",
                urlsplit(m["url"]).path,
                re.I,
            )
        ]
    a, b = bounds(s)
    fmt = lambda t: t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    q = (
        "("
        + " OR ".join("from:" + x for x in names)
        + ") -is:retweet "
        + ('"' + term + '"' if term else "")
    )
    items = (
        get(
            "https://api.x.com/2/tweets/search/all",
            {
                "query": q.strip(),
                "start_time": fmt(a),
                "end_time": fmt(min(b, datetime.now(TZ) - timedelta(seconds=30))),
                "tweet.fields": "created_at,author_id",
                "max_results": 50,
            },
            {"Authorization": "Bearer " + token},
        )
        .json()
        .get("data", [])
    )
    return [
        row(
            x["text"],
            "https://x.com/i/status/" + x["id"],
            dt(x["created_at"]),
            x["text"],
        )
        for x in items
    ]


def terms(s, account):
    q = s["topic"]
    if not q:
        return []
    if q.casefold() in TOPICS:
        return TOPICS[q.casefold()]
    if re.search("[一-鿿]", q) and engine.mode() == "在线模型":
        try:
            term = engine.generate("translate", {"title": q}, account, []).strip()
            if re.fullmatch("[A-Za-z0-9 .+-]{2,70}", term):
                return [term, q]
        except Exception:
            pass
    return [q]


def collect(s, account, progress):
    keys = terms(s, account)
    term = keys[0] if keys else ""
    query = s["topic"] or "AI model release agent product"
    jobs = []

    def add(g, name, fn, *args):
        if g in s["groups"]:
            jobs.append((g, name, fn, args))

    for group, fn in [
        ("Hacker News", hn),
        ("GitHub", github),
        ("arXiv", papers),
        ("Reddit", reddit),
    ]:
        add(group, group, fn, s, term)
    if services.settings()["deepseek"]:
        for group, host in [("Reddit", "reddit.com"), ("arXiv", "arxiv.org")]:
            add(group, group + " · 索引", web, s, term or "AI model", host)
        for outlet, host in PRESS.items():
            query_press = (
                (term or "AI product research")
                if outlet.isascii()
                else (s["topic"] or "AI 智能体 产品 实测")
            )
            add("科技媒体", outlet, web, s, query_press, host)
        for lab, host in LABS.items():
            add(
                "机构官网",
                lab,
                web,
                s,
                term
                or (
                    "Muse AI" if lab.startswith("Meta") else "AI news release research"
                ),
                host,
            )
        for q in (
            [query, term + " research release"]
            if keys
            else [
                "AI 新产品 功能 发布 智能体",
                "AI 技术 研究 模型 发布 GRM",
                "AI product launches updates",
            ]
        ):
            add("全网", q, web, s, q)
        add(
            "研究员", "研究员公开博客", web, s, term or "AI agents", "simonwillison.net"
        )
        add(
            "研究员",
            "研究员公开文章",
            web,
            s,
            term or "AI research",
            "karpathy.github.io",
        )
    for group, field in [("X", "official"), ("研究员", "people")]:
        if services.settings()["deepseek"] or os.getenv("X_BEARER_TOKEN"):
            add(
                group,
                group + " · " + ("API" if os.getenv("X_BEARER_TOKEN") else "索引"),
                social,
                s,
                term,
                field,
            )
    stats = {
        g: dict(total=0, finished=0, failed=0, count=0, details=[]) for g in s["groups"]
    }
    for g, *_ in jobs:
        stats[g]["total"] += 1
    progress(stats)
    buckets = {g: [] for g in stats}
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = {pool.submit(fn, *args): (g, name) for g, name, fn, args in jobs}
        for future in as_completed(pending):
            g, name = pending[future]
            state = stats[g]
            n = 0
            try:
                for item in future.result():
                    day = (
                        date.fromisoformat(item["date"]).isoformat()
                        if re.fullmatch(r"\d{4}-\d\d-\d\d", item.get("date", ""))
                        else ""
                    )
                    if not s["start"] <= day <= s["end"]:
                        continue
                    u = urlsplit(item["url"])
                    if (
                        u.scheme not in ("http", "https")
                        or not u.hostname
                        or not item["title"]
                    ):
                        continue
                    if g == "机构官网" and u.hostname.startswith(
                        ("community.", "forum.", "forums.")
                    ):
                        continue
                    text = item["title"] + " " + item["summary"]
                    if keys and not any(k.lower() in text.lower() for k in keys):
                        continue
                    if (
                        not keys
                        and g not in ("arXiv", "GitHub")
                        and not AI.search(text)
                    ):
                        continue
                    item["url"] = u._replace(fragment="").geturl()
                    item.update(
                        source=name if g in ("机构官网", "科技媒体") else g, group=g
                    )
                    buckets[g].append(item)
                    n += 1
                msg = str(n) + " 条候选"
            except Exception as exc:
                state["failed"] += 1
                msg = (
                    "HTTP " + str(exc.response.status_code)
                    if isinstance(exc, httpx.HTTPStatusError)
                    else "请求失败"
                )
            from . import meter

            meter.trace("检索信源", group=g, source=name, result=msg)
            state["finished"] += 1
            state["details"].append(name + " · " + msg)
            state["count"] += n
            progress(stats)
    seen = set()
    titles = set()
    rows = []
    for group in sorted(stats, key=lambda g: g == "全网"):
        for r in sorted(buckets[group], key=lambda x: x["date"], reverse=True):
            url = r["url"].rstrip("/")
            title = re.sub(r"\W", "", r["title"]).lower()[:75]
            if url in seen or title in titles:
                continue
            rows.append(r)
            seen.add(url)
            titles.add(title)
    for g, v in stats.items():
        v["count"] = sum(x["group"] == g for x in rows)
    progress(stats)
    return rows, select_sources(rows)


def select_sources(rows):
    chosen = []
    for i in range(16):
        for g in [
            "机构官网",
            "研究员",
            "X",
            "全网",
            "Hacker News",
            "GitHub",
            "arXiv",
            "Reddit",
        ]:
            options = [r for r in rows if r["group"] == g]
            if g == "全网":
                options.sort(
                    key=lambda r: urlsplit(r["url"]).hostname not in LABS.values()
                )
            if g == "机构官网":
                options.sort(
                    key=lambda r: (
                        "docs." in r["url"] or "help." in r["url"],
                        not any(
                            v in r["url"]
                            for v in ["/blog/", "/news/", "/index/", "/research/"]
                        ),
                    )
                )
            if len(options) > i:
                chosen.append(options[i])
    return chosen[:20]
