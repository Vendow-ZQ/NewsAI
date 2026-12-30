"""Provider schemas, illustration routing, voice and caption integration (no live credentials)."""

import base64
import io
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx
import pytest
from PIL import Image

from workbench import art, services


def test_providers(monkeypatch, tmp_path):
    monkeypatch.setenv("DEEPSEEK_SEARCH_API_KEY", "test-a")
    monkeypatch.setenv("IMAGE_BASE_URL", "https://test.invalid/v1")
    monkeypatch.setenv("IMAGE_API_KEY", "test-i")
    monkeypatch.setenv("IMAGE_MODEL", "image")
    monkeypatch.setenv("NEWSAI_OFFLINE", "0")
    buf = io.BytesIO()
    Image.new("RGB", (100, 100), "blue").save(buf, "PNG")

    def reply(url, **kw):
        body = kw["json"]
        token = kw["headers"]["Authorization"]
        item = {
            "title": "<strong>标题</strong>",
            "url": "https://example.org/a",
            "content": "正文",
        }
        if url.endswith("/search"):
            assert token == "Bearer test-a" and body["need_content"]
            data = {"results": [item]}
        else:
            assert token == "Bearer test-i" and url.endswith("/images/generations")
            data = {"data": [{"b64_json": base64.b64encode(buf.getvalue()).decode()}]}
        return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", reply)
    with pytest.raises(ValueError):
        services.search("题", "unknown")
    result = services.search("题", "deepseek")[0]
    assert result["title"] == "标题" and result["summary"] == "正文"
    row = art.illustrate(dict(title="AI", article="设想未来编辑部的样子。"), tmp_path)[
        0
    ]
    assert row["kind"] == "AI 插画" and (tmp_path / Path(row["url"]).name).exists()


def test_routes(monkeypatch, tmp_path):
    monkeypatch.setenv("NEWSAI_OFFLINE", "1")
    j = dict(
        title="报道",
        article="推文 https://x.com/example/status/1\nGitHub 仓库 https://github.com/sample/repo\n在界面中点击按钮\n对比 A 和 B\n总结：观点 <script>\n来源：其他",
    )
    rows = art.illustrate(j, tmp_path)
    assert [x["kind"] for x in rows] == [
        "X 原帖",
        "GitHub",
        "产品截图",
        "原创 SVG",
        "原创 SVG",
    ]
    assert not any(r["url"] for r in rows[:3])
    for r in rows[3:]:
        root = ET.parse(tmp_path / Path(r["url"]).name).getroot()
        assert not any(e.tag.endswith("script") for e in root.iter())


def test_voice_inputs(tmp_path):
    assert services.voice(tmp_path, "口播", "self") == ""
    with pytest.raises(ValueError):
        services.save_voice(tmp_path, b"invalid format")


@pytest.mark.parametrize(
    "mode,expected", [("ai", "tide"), ("ai-stella", "stella"), ("ai-tide", "tide")]
)
def test_cloud_voice_selection(monkeypatch, tmp_path, mode, expected):
    monkeypatch.setenv("DEEPSEEK_TTS_API_KEY", "test")
    monkeypatch.setenv("DEEPSEEK_TTS_VOICE", "tide")

    def reply(url, **kw):
        assert kw["json"]["voice_id"] == expected
        return httpx.Response(200, content=b"voice", request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", reply)
    monkeypatch.setattr(services, "save_voice", lambda folder, content: content)
    assert services.voice(tmp_path, "测试", mode) == b"voice"


def test_evidence_before_cards(monkeypatch, tmp_path):
    from workbench import broadcast

    monkeypatch.setenv("NEWSAI_OFFLINE", "0")
    monkeypatch.setattr(
        art, "_evidence", lambda *args: ("/media/diagram.png", args[0], "正文内嵌图")
    )
    article = "\n".join(
        ["我的建议是对照任务结果判断实际效果。"] * 10 + ["论文指出输入和输出可以并行。"]
    )
    ref = dict(match="论文", kind="网页截图", url="https://example.org/report")
    rows = art.illustrate(dict(title="语音", article=article, evidence=[ref]), tmp_path)
    assert rows[-1]["paragraph"] == 11 and rows[-1]["url"].endswith("png")
    shots = broadcast.storyboard("翻开论文，看看依据。\n他说“等等，改成两段”。", rows)
    assert shots[0]["url"] == rows[-1]["url"]
    assert shots[1]["kind"] == "quote" and not shots[1]["url"]


def test_prodlab_cover(tmp_path):
    from workbench import media

    path = tmp_path / "cover.png"
    media.poster(path, "语音助手该停吗？", "例子", "ProdLab")
    with Image.open(path) as image:
        assert image.size == (1080, 1440)
        assert image.getpixel((0, 0)) == (243, 240, 229)
