"""Offline checks for the reel, the first video frame and share-cover crops."""

import json

import imageio_ffmpeg
import pytest
from PIL import Image, ImageChops, ImageStat

from workbench import broadcast, engine, film42


def rows(count):
    return [
        {
            "text": "顾客让助手再查一次周四晚上的空位，只有免手续费时才能下单。",
            "cue": "周四",
            "layers": [["dot", "disc", "red", 70, 100, 62, 62, "", 400, 440]],
        }
        for _ in range(count)
    ]


@pytest.mark.parametrize(
    "platform", ["原片", "小红书", "抖音", "视频号", "B站", "横屏"]
)
def test_vertical_platform(platform):
    html, _, _, w, h = broadcast._document("问题", "口播。", "ProdLab", platform, None)
    assert 9 * h == 16 * w if platform != "横屏" else 9 * w == 16 * h
    assert "frame(t)" in html


def test_edition_duration_and_assets(monkeypatch):
    short = rows(4)
    long = rows(11)
    long[1]["asset"] = "P2"
    attempts = iter([short, long])
    monkeypatch.setattr(engine, "ask", lambda *_: json.dumps(next(attempts)))
    result = film42.direct(
        {"article": "长文" * 410}, {}, [], [{"id": "P2"}], broadcast._parts
    )
    assert 60 <= film42.estimated_seconds(result["script"]) <= 90
    assert result["direction"][1]["stageHeight"] == 520
    silent = film42.compile_score(rows(10), "", set(), broadcast._parts)
    _, _, seconds, _, _ = broadcast._document(
        "测试", silent["script"], "ProdLab", "原片", None, direction=silent["direction"]
    )
    assert 60 <= seconds <= 90
    assert [shape[1] for shape in result["direction"][1]["layers"]] == ["image", "disc"]


def test_first_frame_and_exports(tmp_path):
    package = film42.compile_score(rows(3), "", set(), broadcast._parts)
    path = tmp_path / "vertical.mp4"
    broadcast.render(
        path,
        "助手凭什么替我下单？",
        package["script"],
        "ProdLab｜产品与商业研究",
        direction=package["direction"],
    )
    for suffix, size in (
        ("cover", (1080, 1920)),
        ("social", (1080, 1440)),
        ("wechat", (1410, 600)),
    ):
        with Image.open(path.with_suffix(f".{suffix}.png")) as im:
            assert im.size == size
    from workbench import qa41

    qa41.frames({"video": path.name}, tmp_path)
    with Image.open(path.with_suffix(".review.jpg")) as preview:
        assert preview.width * 16 == preview.height * 9
    decoded = imageio_ffmpeg.read_frames(str(path))
    try:
        dims = next(decoded)["size"]
        assert dims == (720, 1280)
        first = Image.frombytes("RGB", dims, next(decoded))
        with Image.open(path.with_suffix(".cover.png")) as im:
            reference = im.resize(dims)
            difference = ImageStat.Stat(ImageChops.difference(first, reference))
            assert max(difference.mean) < 5
    finally:
        decoded.close()
    html = path.with_suffix(".html").read_text()
    assert "data:image/png;base64" in html and 'id="subtitles"' in html
