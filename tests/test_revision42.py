"""Exercise real LangGraph review/rework routing with isolated SQLite and no network."""

import importlib.util
import json
import sys
from pathlib import Path

import dotenv
import httpx
import pytest

from workbench import revision42


def issue(target):
    return {
        "target": target,
        "problem": "待核对" if target != "human" else "转载授权未确认",
        "location": "第1段",
        "fix": "标清研究条件" if target != "human" else "联系作者",
    }


def job():
    return {
        "id": "issue",
        "pipeline": "4.2",
        "mode": "在线模型",
        "topic": "研究条件",
        "account": {"name": "测试账号"},
        "memories": [],
        "tracking": {"topic": "AI"},
        "references": [{"url": "https://example.org/ref"}],
        "research": [{"ref": 1, "mode": "原文节选", "text": "材料"}],
        "article": "原稿[1]",
        "history": [{"article": "原稿[1]"}],
        "poster": "cover.png",
        "illustrations": [{"url": "old.svg"}],
        "script": "旧口播",
        "video": "old.mp4",
        "audio": "old.mp3",
        "voice_mode": "ai",
        "storyboard": [{"url": "old.svg", "chars": ["大字段"], "src": "大字段"}],
        "active": [],
        "events": [],
        "done": ["小文", "小图", "小播"],
        "rounds": 0,
        "status": "运行中",
        "pause": False,
        "phase": "review",
        "approved": None,
        "clips": {},
    }


@pytest.fixture
def server(tmp_path, monkeypatch):
    # Never import workbench.server into sys.modules; another suite may own its DB.
    monkeypatch.setenv("NEWSAI_DATA", str(tmp_path))
    monkeypatch.setenv("NEWSAI_OFFLINE", "1")
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **kw: False)

    def offline(*a, **kw):
        pytest.fail("network call attempted during isolated workflow")

    monkeypatch.setattr(httpx.Client, "send", offline)
    spec = importlib.util.spec_from_file_location(
        "workbench._revision42_test_server",
        Path(revision42.__file__).with_name("server.py"),
    )
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    try:
        assert module.DATA == tmp_path
        monkeypatch.setattr(module.engine, "mode", lambda: "在线模型")
        monkeypatch.setattr(
            module.media_review,
            "inspect",
            lambda j, _: {
                "version": len(j["history"]),
                "images": 1,
                "reused": 1,
                "audio": True,
                "shots": 1,
                "missing": [],
            },
        )
        monkeypatch.setattr(
            module.qa41,
            "frames",
            lambda *_: {"warnings": [], "seconds": 12, "samples": 1},
        )
        monkeypatch.setattr(module, "asset", lambda *_: "new-cover.png")
        monkeypatch.setattr(module.art, "illustrate", lambda *_: [{"url": "new.svg"}])
        monkeypatch.setattr(
            module.broadcast, "direct", lambda *_: {"script": "新口播", "direction": []}
        )
        monkeypatch.setattr(
            module,
            "scene_set",
            lambda j, *_: {
                "video": f"clip-{j['rounds']}.mp4",
                "audio": "new.mp3",
                "storyboard": [{"url": j["illustrations"][0]["url"]}],
            },
        )
        yield module
    finally:
        module.pool.shutdown(wait=True)
        module.db.close()


def run(server, monkeypatch, reviews, *, plan=None, rewrite="改稿[1]", **changes):
    pending = iter(reviews)

    def ask(system, payload):
        if system == revision42.RUBRIC:
            assert all(
                "chars" not in shot and "src" not in shot
                for shot in payload["storyboard"]
            )
            requested = next(pending)
            if isinstance(requested, str):
                return requested
            return json.dumps(
                {"summary": "检查完毕", "issues": [issue(t) for t in requested]}
            )
        if "issues" in payload:
            assert all(i["target"] != "human" for i in payload["issues"])
            # Model over-assignments must not expand the reviewers' work order.
            return (
                plan
                if plan is not None
                else json.dumps(dict.fromkeys(revision42.OWNERS, "具体操作"))
            )
        assert "article" in payload["revision_notes"]
        return json.dumps(
            dict(edits=[dict(paragraph=1, old=payload["paragraphs"][0], new=rewrite)])
        )

    monkeypatch.setattr(server.engine, "ask", ask)
    server.save({**job(), **changes})
    server.execute("issue", "review")
    return server.job("issue")


@pytest.mark.parametrize(
    ("targets", "route"),
    [
        (["article"], ["小文"]),
        (["poster"], ["小图", "小播"]),
        (["script"], ["小播"]),
        (["article", "script", "human"], ["小文", "小播"]),
    ],
)
def test_rework_rechecks_only_affected_dependencies(
    server, monkeypatch, targets, route
):
    j = run(server, monkeypatch, [targets], approved=1, clips={"x": "stale.mp4"})
    assert j["status"] == "待审核", j.get("error")
    starts = [e["agent"] for e in reversed(j["events"]) if e["msg"].startswith("开始")]
    assert starts == ["小审", "小改", *route, "系统"]
    assert j["rounds"] == 1 and not j["needs_revision"]
    assert j["approved"] is None and not j["clips"]
    assert j["article"] == ("改稿[1]" if "小文" in route else "原稿[1]")
    assert j["storyboard"][0]["url"] == ("new.svg" if "小图" in route else "old.svg")
    assert [r["video"] for r in j["review_log"]] == ["old.mp4"]
    assert set(j["review_log"][0]["assignments"]) == set(targets) - {"human"}
    assert "revision_notes" not in j and "prior_review" not in j


def test_single_review_cutoff(server, monkeypatch):
    j = run(server, monkeypatch, [["article"]])
    assert j["status"] == "待审核" and j["rounds"] == 1
    assert [r["version"] for r in j["review_log"]] == [1]
    assert "仅复核文件" in j["review"] and not j["needs_revision"]
    assert not j["approved"] and not j["clips"]


@pytest.mark.parametrize("flags", [[], ["human"]])
def test_unlicensed_external_media_always_goes_to_human(server, monkeypatch, flags):
    j = run(
        server,
        monkeypatch,
        [flags],
        illustrations=[{"url": "figure.png", "origin": "https://example.org"}],
    )
    assert j["status"] == "待审核" and not j["rounds"]
    assert [i["target"] for i in j["issues"]] == ["human"]
    assert "授权" in j["review"] and not j["approved"]


def test_self_recording_is_never_overwritten(server, monkeypatch):
    j = run(server, monkeypatch, [["script", "article"]], voice_mode="self")
    assert j["status"] == "待审核" and not j["rounds"]
    assert j["audio"] == "old.mp3" and j["issues"][0]["target"] == "human"


def test_style_guard_can_trigger_rewrite(server, monkeypatch):
    j = run(server, monkeypatch, [[], []], article="我会首先审查[1]")
    assert j["rounds"] == 1 and j["article"] == "改稿[1]"


@pytest.mark.parametrize(
    ("response", "options", "phase"),
    [
        ("invalid", {}, "review"),
        ('{"summary":"ok","issues":[{"target":"other"}]}', {}, "review"),
        (["script"], {"plan": "invalid"}, "coordinate"),
        (["article"], {"rewrite": "错误编号[99]"}, "rewrite"),
    ],
)
def test_bad_model_result_stops_before_downstream_work(
    server, monkeypatch, response, options, phase
):
    j = run(server, monkeypatch, [response], **options)
    assert j["status"] == "执行失败" and j["phase"] == phase and not j["active"]
    assert j["error"] and not j["approved"] and len(j["history"]) == 1


def test_rejected_picture_does_not_return(monkeypatch):
    from workbench import revision42

    answers = iter(["invalid", '{"poster":"撤掉 P3"}'])
    monkeypatch.setattr(revision42.engine, "ask", lambda *args: next(answers))
    job = dict(
        topic="稿",
        review="审",
        review_log=[{}],
        issues=[dict(target="poster", location="配图 P3", problem="无关", fix="移除")],
        illustrations=[
            {"id": "P3", "source": "rejected"},
            {"id": "P30", "source": "good"},
        ],
    )
    assert revision42.coordinate(job)["rejected_sources"] == ["rejected"]


def test_trace_records_results_and_excludes_private_fields(server, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sample-secret")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.org/v1")
    monkeypatch.setattr(server.engine, "system_proxy", lambda *_: None)

    def respond(*args, **kwargs):
        return httpx.Response(
            200,
            json=dict(
                choices=[
                    dict(
                        message=dict(content="已选题", reasoning_content="hidden-text")
                    )
                ],
                usage=dict(prompt_tokens=31, completion_tokens=9, total_tokens=40),
            ),
        )

    monkeypatch.setattr(httpx, "post", respond)

    @server.meter.measured
    def sample():
        j = job()
        j["active"] = ["小编"]
        server.event(j, "小编", "开始")
        server.begin_trace(j, "topic")
        server.save(j)
        server.engine.ask("选题规则", {"documents": ["原文"]})
        server.meter.trace(
            "工具", url="https://example.org/path?secret=abc", result="sample-secret"
        )
        assert server.state_job(json.dumps(j))["live_metrics"]["total"] == 40
        return j["events"][0]["trace"]

    tid = sample()
    rows = server.read_trace("issue", tid)
    assert rows[1]["data"]["prompt"].startswith("选题规则")
    assert rows[1]["data"]["call_id"] == rows[2]["data"]["call_id"]
    assert rows[2]["data"]["output"] == "已选题"
    assert rows[-1]["data"]["url"] == "https://example.org/path"
    assert server.read_trace("issue", "absent") == []
    assert "hidden-text" not in str(rows) and "sample-secret" not in str(rows)


def test_manual_changes_do_not_buy_a_second_review(server, monkeypatch):
    j = run(server, monkeypatch, [[]])
    server.invalidate(j, ["review", "distribution"])
    j.update(status="运行中", phase="review", rounds=0)
    server.save(j)
    server.execute(j["id"], "review")
    latest = server.job(j["id"])
    assert latest["status"] == "待审核"
    assert len(latest["review_log"]) == 1
    assert "仅复核文件" in latest["review"]


def test_source_headline_does_not_trigger_new_title(monkeypatch):
    data = job()
    data.update(
        revision_notes={"article": "引用报道标题，说明只读到摘要"},
        issues=[issue("article")],
    )
    replies = iter(
        [json.dumps(dict(edits=[dict(paragraph=1, old="原稿", new="改稿")]))]
    )
    monkeypatch.setattr(revision42.engine, "ask", lambda *args: next(replies))
    assert "topic" not in revision42.rewrite(data)


def test_local_patch_preserves_whitespace_and_rejects_unbounded_changes():
    source = "首段[1]\n\n错字[2]\n## 结尾\n"
    fix = dict(paragraph=2, old="错字", new="改正")
    assert revision42.apply_edits(source, [fix]) == source.replace("错字", "改正")
    for edits in (
        [fix, fix],
        [dict(fix, new="拆\n段")],
        [dict(fix, old="不存在")],
        [dict(fix, paragraph=0)],
        [dict(fix, old="错字[2]", new="")],
    ):
        with pytest.raises(ValueError):
            revision42.apply_edits(source, edits)


def test_evidence_and_package(tmp_path):
    from workbench import wechat, qa41
    import io
    import zipfile

    (tmp_path / "image.png").write_bytes(b"image")
    j = job()
    j.update(
        article="开头 42%[1]\n\n## 详情\n第二段[1]",
        illustrations=[dict(paragraph=1, url="/media/image.png", ref=2)],
        poster="",
    )
    rows, warnings = qa41.evidence(j)
    assert rows[0]["original"] == [1] and len(warnings) == 2
    with zipfile.ZipFile(io.BytesIO(wechat.export(j, tmp_path))) as z:
        text = z.read("article.md").decode()
        assert (
            text.index("开头") < text.index("images/image.png") < text.index("## 详情")
        )
        assert z.read("images/image.png") == b"image"
        assert "https://example.org/ref" in text
    j["illustrations"][0]["url"] = "/media/../image.png"
    with pytest.raises(ValueError):
        wechat.export(j, tmp_path)


def test_only_named_shot_changes(monkeypatch):
    from workbench import broadcast, film42

    old = [
        dict(text=t, layers=[["c", "disc", "red", 200, 100, 20, 20, ""]])
        for t in ("开始。", "中间。", "结束。")
    ]
    direction = film42.compile_score(old, "稿", set(), broadcast._parts)["direction"]
    j = dict(
        article="稿",
        previous_direction=direction,
        revision_notes={"script": "修改"},
        issues=[dict(target="script", location="第2镜")],
    )
    monkeypatch.setattr(
        film42.engine,
        "ask",
        lambda *_: json.dumps([dict(old[1], shot=2, text="改了。")]),
    )
    revised = film42.direct(j, {}, [], [], broadcast._parts)["direction"]
    assert [r["text"] for r in revised] == ["开始。", "改了。", "结束。"]
    assert revised[::2] == direction[::2]
