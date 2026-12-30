"""No network or paid model calls in the editorial tests."""

import json

import httpx
import pytest

from workbench import editorial

EXCERPT = "A customer chooses a time slot and confirms the booking."


def task():
    return {
        "title": "产品双周报",
        "tracking": {"topic": "助手", "start": "2026-03-01", "end": "2026-03-14"},
        "references": [
            {
                "url": f"https://example.com/{n}",
                "title": f"标题{n}",
                "summary": f"摘要{n}",
            }
            for n in range(1, 5)
        ],
    }


def assignment(numbers):
    return json.dumps(
        {
            "topic": "助手能替你确认吗？",
            "question": "人在哪里接管？",
            "decision": "是否自动提交",
            "counterpoint": "隐藏的限制",
            "visual": "标出人工确认",
            "refs": numbers,
        }
    )


def test_story_uses_original_source_indices(monkeypatch):
    calls = []

    def ask(system, payload):
        calls.append(payload)
        if len(calls) == 1:
            return (
                "```json\n"
                + assignment([4, 4, 1, False, 0, 5, "https://ignored.invalid/"])
                + "\n```"
            )
        if len(calls) == 2:
            return "草稿[4]"
        return (
            "确认预约。[4]\n\n补充材料。[1]\n===PROOF===\n"
            f"[4] {EXCERPT}\n[1] {EXCERPT}\n[4] This quote was invented."
        )

    def read(url):
        if url.endswith("/1"):
            raise httpx.ConnectError("unavailable")
        return EXCERPT * 140 + "The limitations section."

    monkeypatch.setattr(editorial.engine, "ask", ask)
    monkeypatch.setattr(editorial.sources, "read", read)
    j = task()
    profile = {"markdown": "读者为产品经理"}
    j.update(editorial.plan(j, profile, ["偏好短句"]))
    assert j["brief"]["refs"] == [4, 1]
    original, summary = j["research"]
    assert original["mode"] == "原文节选" and original["text"].endswith(
        "The limitations section."
    )
    assert len(original["text"]) <= 6200
    assert summary["text"] == "摘要1" and summary["mode"] == "检索摘要"
    result = editorial.write(j, profile, ["偏好短句"])
    assert result["article"] == "确认预约。[4]\n\n补充材料。[1]"
    assert result["citations"] == [4, 1]
    assert result["proof"] == [{"ref": 4, "quote": EXCERPT}]
    assert calls[-1]["draft"] == "草稿[4]"
    assert len(calls) == 3
    assert all(
        c["preferences"] and c["account"]["markdown"] == profile["markdown"]
        for c in calls
    )


@pytest.mark.parametrize("answer", ["{}", "坏 JSON", assignment([True, -1, 12])])
def test_no_model_invented_addresses(monkeypatch, answer):
    monkeypatch.setattr(editorial.engine, "ask", lambda *args: answer)
    monkeypatch.setattr(
        editorial.sources, "read", lambda url: pytest.fail("未验证的来源")
    )
    with pytest.raises(ValueError):
        editorial.plan(task(), {}, [])


@pytest.mark.parametrize("body", ["无出处", "[2]", "[1][2]", "[1,2]", "[1]伪造[99]"])
def test_invalid_citations(body):
    with pytest.raises(ValueError):
        editorial._final(body, [{"ref": 1}])


def test_human_reassignment_researches_again(monkeypatch):
    j = task()
    j.update(
        topic="按新方向报道",
        brief={"topic": "旧稿"},
        research=[{"ref": 2, "url": "旧链接"}],
    )
    answers = iter([assignment([3]), "初稿[3]", "改稿[3]"])
    monkeypatch.setattr(editorial.engine, "ask", lambda *a: next(answers))
    monkeypatch.setattr(editorial.sources, "read", lambda url: EXCERPT * 5)
    result = editorial.write(j, {}, [])
    assert result["brief"]["topic"] == j["topic"]
    assert result["research"][0]["ref"] == 3


def test_pitch_checks_evidence_and_separates_headline(monkeypatch):
    job = task()
    job.update(
        pipeline="4.2",
        topic="待核标题",
        brief={"topic": "待核标题", "refs": [1]},
        research=[
            dict(ref=1, url=job["references"][0]["url"], text="", mode="检索摘要")
        ],
    )
    answers = iter(["初稿[1]", "===TITLE=== 核查后的标题\n独立正文[1]"])
    monkeypatch.setattr(editorial.engine, "ask", lambda *args: next(answers))
    with pytest.raises(ValueError, match="只有标题"):
        editorial.write(job, {}, [])
    job["research"][0]["text"] = EXCERPT
    out = editorial.write(job, {}, [])
    assert out["topic"] == out["brief"]["topic"] == "核查后的标题"
    assert out["article"] == "独立正文[1]"


def test_stale_headline_count_is_not_source_evidence(monkeypatch):
    sources = [{"title": "4000条", "text": "8,000+ items"}]
    monkeypatch.setattr(editorial.engine, "ask", lambda *args: "技能榜单怎么了？")
    assert (
        editorial.checked_title("4000条", "4000条未经确认", sources)
        == "技能榜单怎么了？"
    )
    assert editorial.checked_title("8000条", "8,000 条已确认", sources) == "8000条"

def test_incomplete_headline_number(monkeypatch):
    monkeypatch.setattr(editorial.engine, "ask", lambda *args: "技能榜为何出现冒牌工具？")
    assert editorial.checked_title("榜单被约万个技能占据", "技能榜", []) == "技能榜为何出现冒牌工具？"
