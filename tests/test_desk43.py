"""Offline regression checks for event clusters and long-form sourcing."""

import json

from workbench import desk42, editorial, engine, meter


def pitch(n, refs, score):
    return {
        "topic": f"产品{n}的新功能",
        "question": f"功能{n}改变谁的行为",
        "reason": "原始数据与独立测试",
        "decision": "是否采用",
        "counterpoint": "对照失败",
        "visual": "截图",
        "scores": dict.fromkeys(("impact", "audience", "fit", "evidence"), score),
        "refs": refs,
    }


def test_archive_adds_sources_without_counting_mirrors(monkeypatch):
    hits = [
        {
            "title": f"报道{n}",
            "url": f"https://press{n}.example/{n}",
            "summary": f"摘要{n}",
        }
        for n in range(1, 101)
    ]
    hits[3].update(summary="完整的同源通讯社稿件" * 10)
    hits[4].update(summary=hits[3]["summary"])
    hits[5].update(url="https://news.press1.example/6")
    hits[6].update(title="转载：独家调查")
    hits[7].update(url="https://x.com/example/status/8")
    seen = []

    def ask(system, payload):
        if "初筛一批" in system:
            return json.dumps({"ids": [payload["candidates"][0]["id"]]})
        assert [r["id"] for r in payload["candidates"]] == [1, 2, 3]
        assert {r["id"] for r in payload["archive"]} == set(range(4, 101))
        return json.dumps(
            {
                "pitches": [
                    pitch(2, [2], 83),
                    pitch(1, [1, 4, 5, 6, 7, 8, 9, 10, 11], 80),
                    pitch(3, [3], 70),
                ]
            }
        )

    monkeypatch.setattr(engine, "ask", ask)
    monkeypatch.setattr(meter, "trace", lambda name, **kw: seen.append(name))
    out = desk42.select({"hits": hits}, {}, [])
    p = out["pitches"][0]
    assert p["score"] == 85 and p["coverage"]["domains"] == 5
    assert [out["references"][n - 1]["title"] for n in p["refs"]] == [
        f"报道{i}" for i in (1, 4, 6, 8, 9, 10, 11)
    ]
    assert seen.count("事件聚类") == 3


def test_tracking_and_event_neighbors():
    rows = [
        {
            "title": "OpenAI launches ExampleKit agents",
            "url": "https://news.cn/story?utm_source=x",
        },
        {"title": "转载标题", "url": "https://www.news.cn/story"},
        {
            "title": "ExampleKit from OpenAI goes live",
            "url": "https://interview.cn/story",
        },
        {"title": "OpenAI names new CFO", "url": "https://biz.cn/exec"},
    ]
    pool = desk42._unique(rows)
    assert set(pool) == {1, 3, 4}
    assert desk42._hints(pool) == {1: [3], 3: [1]}


def test_long_source_budget_and_trace(monkeypatch):
    rows = [
        {"title": f"研究{n}", "url": f"https://a{n}.cn/news?token=SECRET"}
        for n in range(12)
    ]
    seen = []
    monkeypatch.setattr(meter, "trace", lambda name, **kw: seen.append(kw["result"]))
    monkeypatch.setattr(
        editorial.sources, "read", lambda url: "正文" * 22000 + "限制及结论"
    )
    all_rows = desk42.research({"refs": list(range(1, 13))}, rows)
    assert len(all_rows) == len(seen) == 12
    assert all("SECRET" not in x for x in seen)
    assert all(r["text"].endswith("限制及结论") for r in all_rows)
    assert 47000 < sum(len(r["text"]) for r in all_rows) <= 48000
    lead = desk42.research({"refs": [1, 2]}, rows)
    assert len(lead[0]["text"]) > 15000


def test_headline_names_the_participant(monkeypatch):
    monkeypatch.setattr(
        engine, "ask", lambda *a: "OpenAI 让助手明天再来，网站还记得你吗？"
    )
    title = editorial.checked_title(
        "边界变了，问题还在",
        "OpenAI 让助手明天再来。",
        [{"text": "OpenAI documentation"}],
    )
    assert title.startswith("OpenAI")


def test_press_has_site_and_period_limits(monkeypatch):
    from workbench import tracker

    monkeypatch.setattr(tracker.services, "settings", lambda: {"deepseek": True})

    def search(q, provider):
        host = q.split("site:")[1].split()[0]

        def item(name, date, domain):
            return dict(
                url="https://" + domain + "/article",
                date=date,
                title="智能体 " + name + host,
                snippet="测评",
                summary="",
            )

        return [
            item("实测", "2026-12-22", host),
            item("外站", "2026-12-22", "example.org"),
            item("旧稿", "2025-10-01", host),
        ]

    monkeypatch.setattr(tracker.services, "search", search)
    s = dict(topic="Agent", start="2026-12-17", end="2026-12-30", groups=["科技媒体"])
    hits, _ = tracker.collect(s, {}, lambda *_: None)
    assert {x["source"] for x in hits} == set(tracker.PRESS)
    assert all("实测" in x["title"] for x in hits)
