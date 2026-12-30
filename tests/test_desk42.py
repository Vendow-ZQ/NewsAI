"""Editorial selection tests. Network and model calls are stubbed."""

import json

import pytest

from workbench import desk42, engine, meter


def _rows(n):
    return [
        {
            "title": f"新闻 {i}",
            "url": f"https://example.org/{i}",
            "summary": f"线索 {i}",
        }
        for i in range(1, n + 1)
    ]


def _pitch(i, score, *more):
    return {
        "topic": f"这件事 {i}",
        "question": f"为什么 {i}",
        "counterpoint": "反例",
        "decision": "决策",
        "visual": "证据",
        "reason": "用户收益",
        "scores": {"impact": score, "fit": 90, "audience": 80, "evidence": 70},
        "refs": [i, *more],
    }


def test_screen_all_batches_with_late_winner(monkeypatch):
    rows = _rows(163)
    screened = []
    account = {"markdown": "账号规范"}

    def mock(system, payload):
        assert payload["account"]["markdown"] == account["markdown"]
        assert payload["preferences"] == ["记忆样例"]
        assert payload["period"]["topic"] == "Agent"
        ids = [r["id"] for r in payload["candidates"]]
        meter.request()
        meter.record({"total_tokens": 5})
        if "初筛一批" in system:
            assert len(ids) <= desk42._BATCH
            screened.extend(ids)
            return json.dumps({"ids": [ids[-1], ids[0]]})
        assert set(ids) == {1, 2, 3, 4, 160, 161, 162, 163}
        return json.dumps(
            {"pitches": [_pitch(1, 50, 162), _pitch(163, 95, 162), _pitch(2, 70, 3)]}
        )

    monkeypatch.setattr(engine, "ask", mock)

    @meter.measured
    def run():
        issue = desk42.select(
            {"hits": rows, "references": rows[:20], "tracking": {"topic": "Agent"}},
            account,
            ["记忆样例"],
        )
        return issue, meter.snapshot()

    issue, metrics = run()
    assert sorted(screened) == list(range(1, 164))
    assert metrics["total"] == 25 and metrics["calls"] == 5
    assert issue["selection"]["total"] == 163 and issue["selection"]["shortlisted"] == 8
    assert issue["references"] == [rows[162], rows[161], rows[1], rows[2], rows[0]]
    assert [p["refs"] for p in issue["pitches"]] == [[1, 2], [3, 4], [5, 2]]
    assert issue["pitches"][0]["score"] == 85.5
    monkeypatch.setattr(desk42.editorial, "_research", lambda pair: pair[1]["url"])
    assert desk42.research(issue["pitches"][1], issue["references"]) == [
        rows[1]["url"],
        rows[2]["url"],
    ]


def test_small_issue_dedup_and_shortfall(monkeypatch):
    rows = _rows(2)
    rows.extend(
        [
            dict(rows[0], url=rows[0]["url"] + "/#x", title="同链接不同标题"),
            dict(rows[1], url="https://example.org/3"),
        ]
    )

    def ask(system, payload):
        assert len(payload["candidates"]) == 2
        return json.dumps(
            {"pitches": [_pitch(2, 91)], "shortfall": "两条都在谈同一个功能"}
        )

    monkeypatch.setattr(engine, "ask", ask)
    issue = desk42.select({"hits": rows}, {}, [])
    assert issue["selection"]["duplicates"] == 2
    assert issue["selection"]["shortfall"] == "两条都在谈同一个功能"
    assert issue["pitches"][0]["refs"] == [1]
    assert issue["references"] == [rows[1]]


@pytest.mark.parametrize("invalid", [[False], [4], [-1], ["1"], [], [1, 400]])
def test_ref_must_come_from_real_candidates(monkeypatch, invalid):
    monkeypatch.setattr(
        engine,
        "ask",
        lambda *_: json.dumps({"pitches": [dict(_pitch(1, 99), refs=invalid)]}),
    )
    with pytest.raises(ValueError):
        desk42.select({"hits": _rows(3)}, {}, [])


def test_corrects_repeated_story(monkeypatch):
    initial = [_pitch(1, 94), _pitch(1, 90), _pitch(3, 70)]
    corrected = [_pitch(n, 95 - n) for n in [1, 2, 3]]
    monkeypatch.setattr(
        engine,
        "ask",
        lambda _, p: json.dumps(
            {"pitches": corrected if "correction" in p else initial}
        ),
    )
    assert len(desk42.select({"hits": _rows(3)}, {}, [])["pitches"]) == 3
