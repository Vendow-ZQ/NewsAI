import json

import pytest

from workbench import broadcast, engine, film42


def score():
    return [
        {
            "text": "哪里分岔？",
            "layers": [
                ["ink1", "path", "ink", 0, 0, 0, 0, "M40 30 L100 150 H400"],
                ["p", "disc", "red", 100, 150, 45, 45, "", 300, 150],
            ],
        },
        {
            "text": "先看数据。",
            "caption": "内部测试",
            "chart": [["任务清晰", "73%"], ["任务模糊", "25%"]],
        },
        {
            "text": "这里继续。",
            "layers": [
                ["p", "disc", "red", 300, 150, 32, 32, "", 490, 150],
                ["a", "text", "ink", 300, 100, 20, 0, "核对目标"],
            ],
        },
    ]


def test_custom_program(monkeypatch):
    def ask(prompt, data):
        assert data["revision_notes"]["script"] == "修改"
        return json.dumps(score())

    monkeypatch.setattr(engine, "ask", ask)
    out = broadcast.direct(
        {
            "mode": "在线模型",
            "pipeline": "4.2",
            "revision_notes": {"script": "修改"},
            "article": "73% 及 25%",
        },
        {},
        [],
    )
    html, *_ = broadcast._document(
        "标题", out["script"], "ProdLab", "原片", None, direction=out["direction"]
    )
    assert "shot.chart.length" in html and "motion==='handoff'" not in html
    assert "M40 30 L100 150 H400" in html


@pytest.mark.parametrize(
    "bad",
    [
        ["e", "script", "red", 0, 5, 4, 4, "alert(1)"],
        ["e", "path", "red", 1, 2, 3, 4, "M20 30<svg>"],
        ["e", "text", "url(test)", 0, 0, 1, 1, "hello"],
        ["e", "disc", "red", 1, 2, 3, float("nan"), ""],
    ],
)
def test_limits(bad):
    with pytest.raises(ValueError):
        film42.layer(bad)


@pytest.mark.parametrize("article", ["73%\n25%", "173% 25%", "33% 26%"])
def test_wrong_chart(article):
    with pytest.raises(ValueError):
        film42.compile_score(score(), article, set(), broadcast._parts)


def test_ctc_scene_and_escaping(monkeypatch, tmp_path):
    from workbench import sync42

    package = film42.compile_score(score(), "73% 25%", set(), broadcast._parts)
    fixture = tmp_path / "narration.aac"
    fixture.write_bytes(b"placeholder")
    monkeypatch.setattr(broadcast, "_sound", lambda *args: 3.0)

    def align(parts, source):
        return [
            {
                "method": "SenseVoice CTC",
                "coverage": 0.97,
                "start": i,
                "end": i + 1,
                "chars": [{"text": line, "start": i, "end": i + 1}],
            }
            for i, line in enumerate(parts)
        ]

    monkeypatch.setattr(sync42, "align", align)
    html, *_ = broadcast._document(
        "</script><iframe>",
        package["script"],
        "Test",
        "原片",
        (fixture, fixture),
        direction=package["direction"],
    )
    assert "<iframe>" not in html
    assert all(
        row["method"] == "SenseVoice CTC" and row["chars"]
        for row in package["direction"]
    )
    assert package["direction"][1]["start"] == 1
    monkeypatch.setattr(sync42, "align", lambda *args: [])
    monkeypatch.setattr(broadcast, "_align", lambda *args: None)
    broadcast._document(
        "标题",
        package["script"],
        "Test",
        "原片",
        (fixture, fixture),
        direction=package["direction"],
    )
    assert all(
        row["method"] == "停顿估算" and not row["chars"] for row in package["direction"]
    )


def test_same_unit_chart():
    chart = [["前", "120 毫秒"], ["后", "38毫秒"]]
    assert film42.validate_chart(chart, "120毫秒降至38 毫秒")[0][1] == "120毫秒"
    with pytest.raises(ValueError):
        film42.validate_chart(
            [["设备价格", "10元"], ["运行时长", "42秒"]], "10元和42秒"
        )


def test_empty_extra_field_is_static():
    layer = ["t", "text", "ink", 100, 120, 28, 0, "排名"]
    assert film42.layer(layer + [""]) == film42.layer(layer)
    with pytest.raises(ValueError):
        film42.layer(layer + [100])


def test_do_not_invent_caption_year():
    j = dict(
        references=[dict(url="a", date="2026-12-21")],
        research=[dict(url="a")],
        direction=[dict(caption="2025-12-21")],
    )
    film42.check_dates(j)
    assert j["direction"][0]["caption"] == "12月21日"


def test_vector_anchors_and_source_band():
    """Regression for the old corner-based script with independent baselines."""
    from playwright.sync_api import Error, sync_playwright

    items = [
        {
            "text": "先看这里。",
            "layers": [
                ["page", "box", "ink", 70, 170, 200, 120, ""],
                ["pageT", "text", "ink", 110, 235, 42, 0, "网页站点"],
                ["idx", "box", "red", 310, 220, 150, 64, ""],
                ["idxT", "text", "white", 330, 255, 42, 0, "索引文件"],
                ["agent", "box", "ink", 300, 380, 230, 90, ""],
                ["agentT", "text", "ink", 360, 430, 42, 0, "编码Agent"],
            ],
        },
        {
            "text": "再来看。",
            "layers": [
                ["moving", "box", "ink", 120, 100, 190, 80, "", 420, 280],
                ["movingT", "text", "ink", 120, 100, 32, 0, "移动标签"],
                ["mark", "disc", "ink", 120, 410, 100, 80, "", 420, 410],
                ["markT", "text", "ink", 120, 410, 27, 0, "Agent"],
            ],
        },
        {
            "text": "原图。",
            "layers": [
                ["bar", "box", "red", 70, 96, 460, 44, ""],
                ["label", "text", "red", 84, 148, 42, 0, "来源"],
            ],
        },
    ]
    result = film42.compile_score(items, "", set(), broadcast._parts)
    html, *_ = broadcast._document(
        "稿件", result["script"], "测试", "原片", None, direction=result["direction"]
    )
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(channel="chrome", headless=True)
        except Error:
            browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(html)
        checks = page.evaluate("""()=>{
            const inspect=t=>{
                const host=document.createElement("div");
                host.innerHTML=scene(t);document.body.append(host);
                const stage=host.querySelector("g[clip-path]");
                const labels=[...stage.querySelectorAll("text")];
                const boxes=labels.map(l=>{
                    const r=l.parentNode.querySelector("rect,ellipse");
                    const b=r.getBBox(), a=l.getBBox();
                    return a.x>=b.x && a.y>=b.y && a.x+a.width<=b.x+b.width &&
                        a.y+a.height<=b.y+b.height && r.getAttribute("fill")!==l.getAttribute("fill");
                });
                return boxes;
            };
            const tests=[inspect(.75),...[.05,.5,.95].map(u=>inspect(D.ends[0]+u*(D.ends[1]-D.ends[0])))];
            D.shots[2].src="data:image/png;base64,";
            const host=document.createElement("div");
            host.innerHTML=scene(D.ends[1]+.8);document.body.append(host);
            const stage=host.querySelector("g[clip-path]");
            const img=stage.querySelector("image").getBBox();
            const text=stage.querySelector("text").getBBox();
            tests.push([!stage.querySelector("rect"),img.y+img.height<text.y]);
            return tests;
        }""")
        browser.close()
    assert checks == [[True, True, True]] + [[True, True]] * 4


def test_repair_assets_preserves_other_shots(monkeypatch):
    score_data = film42.compile_score(score(), "73% 25%", set(), broadcast._parts)
    monkeypatch.setattr(engine, "ask", lambda *a: '{"1":"P1","2":"P1","3":"bad"}')
    film42.match_assets(score_data, [{"id": "P1", "alt": "路径示例"}])
    shots = score_data["direction"]
    assert [s["asset"] for s in shots] == ["P1", "", ""]
    assert (
        shots[0]["layers"][0][1] == "image"
        and shots[1]["chart"]
        and shots[2]["layers"][0][1] == "disc"
    )
