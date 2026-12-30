"""Local v4 regression. Uses a separate database, no live APIs or model credentials."""

import importlib
import time

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as env:
        env.setenv("NEWSAI_DATA", str(tmp_path_factory.mktemp("newsai")))
        for k in (
            "LLM_BASE_URL",
            "LLM_API_KEY",
            "LLM_MODEL",
            "DEEPSEEK_SEARCH_API_KEY",
            "DEEPSEEK_TTS_API_KEY",
            "IMAGE_API_KEY",
        ):
            env.setenv(k, "")
        server = importlib.import_module("workbench.server")
        with TestClient(server.app) as c:
            yield c


def wait_for(c, key, status):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        j = next(x for x in c.get("/api/state").json()["jobs"] if x["id"] == key)
        if j["status"] != "运行中":
            assert j["status"] == status, j["events"][:3]
            return j
        time.sleep(0.08)
    raise TimeoutError(status)


def test_isolated_production(client, monkeypatch):
    import wave
    from workbench import services

    def recording(files, script, mode):
        with wave.open(str(files / "sample.wav"), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes(b"\0" * 16000 * 2 * 6)
        return "/media/sample.wav"

    monkeypatch.setattr(services, "voice", recording)
    c = client
    trend = c.get("/api/state").json()["trends"][0]
    key = c.post("/api/create", json={**trend, "voice_mode": "system"}).json()["id"]

    def send(action, code=200, **payload):
        response = c.post("/api/" + action, json={"id": key, **payload})
        assert response.status_code == code, response.text

    old = wait_for(c, key, "待选题")
    send("approve", 409)
    send("confirm")
    draft = wait_for(c, key, "待审核")
    send("approve", 409, version=old["version"])
    assert draft["poster"] and draft["video"] and draft["article"]
    send("publish", 409)
    send("edit", 422, feedback="无法执行的指令")
    send("edit", feedback="缩短")
    revised = wait_for(c, key, "待审核")
    assert revised["article"] != draft["article"] and len(revised["history"]) == 2
    assert all(
        any(
            e["agent"] == name and e.get("metrics", {}).get("ms", 0) > 0
            for e in draft["events"]
            if e.get("metrics")
        )
        for name in ("小文", "小图", "小播", "小审")
    )
    assert draft["audit"]["version"] == 1
    assert revised["audit"]["version"] == 2
    from workbench import qa41, server

    check = qa41.frames(revised, server.FILES)
    assert check["seconds"] > 0 and check["samples"] == len(revised["storyboard"])
    assert c.get(check["sheet"]).headers["content-type"].startswith("image/jpeg")

    send("illustrate")
    rerender = wait_for(c, key, "待审核")
    assert rerender["video"] != revised["video"]
    assert rerender.get("audio") == revised.get("audio")
    assert rerender["audit"]["shots"]
    send("approve")
    prepared = wait_for(c, key, "待发布")
    assert len(prepared["clips"]) == 4
    for url in prepared["clips"].values():
        assert c.get(url).content[4:8] == b"ftyp"
    send("metric", 409)
    send("publish")
    for views in [250, 1000]:
        send(
            "metric",
            platform="抖音",
            views=views,
            likes=30,
            saves=15,
            date="2025-05-01",
        )
    send("analyze")
    report = wait_for(c, key, "已复盘")
    assert len(report["metrics"]) == 1 and "3.00%" in report["analysis"]
    send("memory", text=report["analysis"])
    assert c.get("/api/state").json()["memories"] == [report["analysis"]]


def test_foreign_origin(client):
    assert (
        client.post(
            "/api/create",
            headers={"origin": "https://other.invalid"},
            json={"title": "x"},
        ).status_code
        == 403
    )


def test_account_markdown(client):
    original = client.get("/api/state").json()["guide"]
    md = "# 研究室\n\n| 字段 | 用法 |\n|---|---|\n| 完整展示名 | **小组 A** |\n\n<script>1</script>"
    payload = dict(guideVersion=original["version"], markdown=md)
    assert client.post("/api/account", json=payload).is_success
    state = client.get("/api/state").json()
    assert state["account"]["name"] == "小组 A"
    guide = state["guide"]
    assert guide["markdown"] == md
    assert "<table>" in guide["html"] and "<script>" not in guide["html"]
    assert client.post("/api/account", json=payload).status_code == 409
    assert client.get("/api/guide/99").status_code == 404


def test_delete_restore_preserves_assets(client):
    key = client.post("/api/create", json={"title": "演示"}).json()["id"]
    draft = wait_for(client, key, "待选题")
    assert draft["account"]["markdown"]
    args = {"id": key, "version": draft["version"]}
    assert client.post("/api/delete", json={**args, "version": 0}).status_code == 409
    assert client.post("/api/delete", json=args).is_success
    state = client.get("/api/state").json()
    assert key not in [j["id"] for j in state["jobs"]]
    assert state["trash"][0]["id"] == key
    assert client.post("/api/restore", json=state["trash"][0]).is_success
    assert wait_for(client, key, "待选题")["topic"] == draft["topic"]


def test_markdown_renders_through_production(client, monkeypatch):
    import io
    import subprocess
    from PIL import Image
    import imageio_ffmpeg
    from workbench import server

    monkeypatch.setenv("NEWSAI_OFFLINE", "1")
    doc = client.get("/api/state").json()["guide"]
    md = "# 测试\n颜色 #A0C0E0 #222222 #CD3400\n封面尺寸 900 × 1200\n隐藏头像"
    assert client.post(
        "/api/account", json={"guideVersion": doc["version"], "markdown": md}
    ).is_success
    key = client.post(
        "/api/create",
        json={
            "title": "配色测试",
            "summary": "观点总结是本次验收的重点。",
            "voice_mode": "self",
        },
    ).json()["id"]
    draft = wait_for(client, key, "待选题")
    assert draft["account"]["markdown"] == md
    assert client.post("/api/confirm", json={"id": key}).is_success
    result = wait_for(client, key, "待审核")
    cover = Image.open(io.BytesIO(client.get(result["poster"]).content))
    assert cover.size == (900, 1200)
    assert cover.getpixel((0, 0)) == (160, 192, 224)
    assert cover.getpixel((895, 70)) == (205, 52, 0)
    assert any(
        "#A0C0E0" in client.get(x["url"]).text
        for x in result["illustrations"]
        if x["url"].endswith(".svg")
    )
    assert "#A0C0E0" in client.get(result["animation"]).text
    data = subprocess.check_output(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-i",
            str(server.DATA / result["video"].lstrip("/")),
            "-frames:v",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "-",
        ]
    )
    pixel = Image.open(io.BytesIO(data)).getpixel((10, 10))
    assert all(abs(a - b) < 8 for a, b in zip(pixel, (160, 192, 224)))


def test_feed_dedup_and_failure(monkeypatch):
    from workbench import feed

    row = dict(
        title="测试", url="https://example.org/a", date=feed.date.today().isoformat()
    )
    monkeypatch.setattr(
        feed, "news", lambda: [row, dict(row, url="javascript:void(0)")]
    )
    monkeypatch.setattr(feed, "github", lambda: [dict(row, url=row["url"] + "#test")])
    monkeypatch.setattr(feed.engine, "fetch_trends", lambda: 1 / 0)
    results, meta = feed.refresh()
    assert results == [row] and "Hacker News" in meta["errors"]


def test_tracking_window_and_reports(client, monkeypatch):
    from workbench import tracker

    def search(s, term):
        assert term in ("world model", "")
        return [
            tracker.row(
                "AI world model", "https://example.com/post", "2025-06-01", "世界模型"
            ),
            tracker.row("AI world model", "https://example.com/post#2", "2025-06-01"),
            tracker.row("AI robots", "https://example.com/end", "2025-06-14"),
            tracker.row("AI world models", "https://example.com/old", "2025-05-31"),
            tracker.row("AI world models", "https://example.com/future", "2025-06-15"),
            tracker.row("AI world models", "javascript:alert(1)", "2025-06-12"),
        ]

    monkeypatch.setattr(tracker, "hn", search)
    config = dict(start="2025-06-01", end="2025-06-14", groups=["Hacker News"])
    for bad in (dict(groups=[]), dict(end="2025-05-31"), dict(groups=["bad"])):
        assert client.post("/api/track", json={**config, **bad}).status_code == 422
    for query, count in [("", 2), ("世界模型", 1)]:
        resp = client.post("/api/track", json={**config, "topic": query})
        job = wait_for(client, resp.json()["id"], "待制作")
        assert len(job["hits"]) == count and job["article"]
        assert len(job["references"]) == count
        assert job["coverage"]["Hacker News"]["count"] == count
        assert not job["video"]
        key = job["id"]
        assert client.post(
            "/api/report", json={"id": key, "topic": "我的新题目"}
        ).is_success
        assert wait_for(client, key, "待制作")["topic"] == "我的新题目"
    original = wait_for(client, key, "待制作")
    replay = client.post("/api/replay", json={"id": key}).json()["id"]
    copy = wait_for(client, replay, "待制作")
    assert copy["baseline"] == key and replay != key and copy["pipeline"] == "4.2"
    for name in ("tracking", "references", "hits", "account", "memories"):
        assert original[name] == copy[name]
    assert wait_for(client, key, "待制作") == original
    assert tracker.dt("2026-12-16T16:00:00Z") == "2026-12-17"


def test_scoped_tracking(monkeypatch):
    from workbench import tracker
    from workbench import services

    monkeypatch.setenv("DEEPSEEK_SEARCH_API_KEY", "dummy")
    monkeypatch.delenv("X_BEARER_TOKEN", raising=False)
    monkeypatch.setattr(
        services,
        "search",
        lambda *args: [
            dict(
                url="https://" + url,
                title="AI launch " + url,
                source=url.split("/")[0],
                date="2025-06-02",
                summary="news",
                snippet="AI",
            )
            for url in (
                "community.openai.com/spam",
                "openai.com/news",
                "fakeopenai.com",
                "x.com/OpenAI/status/100",
                "x.com/other/status/101",
            )
        ],
    )
    s = tracker.spec(
        dict(start="2025-06-01", end="2025-06-03", groups=["机构官网", "X"])
    )
    rows, refs = tracker.collect(s, {}, lambda stats: None)
    assert sorted(r["url"] for r in rows) == [
        "https://openai.com/news",
        "https://x.com/OpenAI/status/100",
    ]
    assert tracker.social(s, "", "official")[0]["url"].endswith("100")


def test_stage_meter():
    from workbench import meter

    @meter.measured
    def run():
        meter.request()
        meter.record({"prompt_tokens": 21, "completion_tokens": 9})
        meter.request()
        meter.record({"input_tokens": 5, "output_tokens": 4, "total_tokens": 9})
        meter.request()
        meter.record(None)
        return meter.snapshot()

    for _ in range(2):
        row = run()
        assert row.pop("ms") > 0
        assert row == dict(input=26, output=13, total=39, reported=2, calls=3)


def test_chat_usage_from_response(monkeypatch):
    from workbench import engine, meter
    import httpx

    monkeypatch.setenv("LLM_BASE_URL", "https://example.com/v1")
    monkeypatch.setenv("LLM_MODEL", "test")
    monkeypatch.setenv("LLM_API_KEY", "test")
    monkeypatch.setattr(engine, "system_proxy", lambda url: None)
    monkeypatch.setattr(
        engine.httpx,
        "post",
        lambda *a, **kw: httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "选题"}}],
                "usage": {
                    "prompt_tokens": 16,
                    "completion_tokens": 4,
                    "total_tokens": 20,
                },
            },
        ),
    )

    @meter.measured
    def sample():
        assert engine._online("topic", {}, {}, []) == "选题"
        return meter.snapshot()

    m = sample()
    assert (m["input"], m["output"], m["total"], m["calls"]) == (16, 4, 20, 1)


def test_misleading_quoted_superlative():
    from workbench.qa41 import findings

    job = dict(
        tracking={"topic": "news"},
        article="参考 [3]",
        references=[{}],
        illustrations=[{"url": "/media/x.png"}],
        storyboard=[dict(text="所谓“全球首个”未经证实", quote="全球首个")],
    )
    flags = findings(job)
    assert any("限定语" in v for v in flags)
    assert any("引用" in v for v in flags)
    assert any("复用" in v for v in flags)


def test_new_script_does_not_recover_old_storyboard(client):
    from workbench import server

    job = {"done": [], "score_retry": "previous"}
    server.invalidate(job, ["script"])
    assert "score_retry" not in job
