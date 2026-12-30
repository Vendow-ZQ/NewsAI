import xml.etree.ElementTree as ET
from pathlib import Path
import pytest
from workbench import sources, art


def test_extract(monkeypatch):
    monkeypatch.setenv("NEWSAI_OFFLINE", "0")
    raw = (
        "<nav><p>NOTNAV</p></nav><p>NOTAD</p><article><p>valid <b>inline</b>"
        + " text" * 35
        + "<script>NOTSCRIPT</script></p></article>"
    )
    monkeypatch.setattr(art, "_get", lambda url, t: (url, "text/html", raw.encode()))
    prose = sources.read("https://example.org")
    assert "NOT" not in prose and "valid inline" in prose


def test_diagram_and_reference(monkeypatch, tmp_path):
    monkeypatch.setenv("NEWSAI_OFFLINE", "0")
    monkeypatch.setattr(
        art,
        "_assignment",
        lambda *_: {
            "pictures": [{"paragraph": 1, "ref": 1}],
            "diagram": {
                "paragraph": 2,
                "heading": "检验<script>",
                "steps": ["提交", "核查", "完成"],
                "checks": ["是否正确", "内容匹配", "结束了吗"],
                "focus": 2,
            },
        },
    )
    monkeypatch.setattr(
        art, "_evidence", lambda url, *_: ("/media/x.png", url, "正文内嵌图")
    )
    j = dict(
        title="试验",
        article="新闻 [2]\n假设示例",
        mode="在线模型",
        tracking={"topic": "试验"},
        references=[{"url": "https://example.org"}, {"url": "https://openai.com"}],
    )
    a, b = art.illustrate(j, tmp_path)
    assert a["origin"] == "https://openai.com" and a["ref"] == 2 and a["id"] == "P1"
    assert b["diagram"] == ["提交", "核查", "完成"] and b["id"] == "P2"
    root = ET.parse(tmp_path / Path(b["url"]).name)
    assert not any(e.tag.endswith("script") for e in root.iter())


def test_redirect_checked(monkeypatch):
    from contextlib import contextmanager
    import httpx, time

    @contextmanager
    def stream(*a, **kw):
        assert a[1] == "https://openai.com/article"
        yield httpx.Response(302, headers={"location": "https://127.0.0.1/private"})

    monkeypatch.setattr(art, "system_proxy", lambda url: "http://localhost:1234")
    monkeypatch.setattr(httpx, "stream", stream)
    with pytest.raises(ValueError, match="非公网"):
        art._get("https://openai.com/article", time.monotonic() + 4)


def test_community(monkeypatch):
    import json

    monkeypatch.setenv("NEWSAI_OFFLINE", "0")
    value = "正文内容" * 60
    data = {
        "props": {
            "pageProps": {
                "fallback": {
                    "current": {"articleInfo": {"articleId": 123, "content": value}}
                }
            }
        }
    }
    test_page = (
        "<p>Copyright © "
        + "Menu " * 60
        + '</p><script id="__NEXT_DATA__" type="application/json">'
        + json.dumps(data)
        + "</script>"
    )
    monkeypatch.setattr(
        art, "_get", lambda url, t: (url, "text/html", test_page.encode())
    )
    assert sources.read("https://cloud.tencent.com.cn/developer/article/123") == value
    with pytest.raises(ValueError):
        sources.read("https://cloud.tencent.com.cn/developer/article/124")
    with pytest.raises(ValueError):
        sources.read("https://example.org/")


def test_chart_first(monkeypatch, tmp_path):
    parser = art._Pictures()
    parser.feed(
        '<article><img src="/hero.png" alt="weaver"><img src="/result.png" alt="Line chart of daily results"></article>'
    )
    assert sorted(parser.options)[0][1] == "/result.png"


def test_contextual_chart_selection():
    line = "78% 达到 AL4，另一个组为14%"
    assert (
        art._relevance("AL4 Above 78%, 14%", line)
        > art._relevance("AL4 Above 78%", line)
        > art._relevance("Spend per researcher", line)
    )
