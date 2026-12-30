import json
import pytest
from workbench import broadcast, engine


def test_direction_and_timing(monkeypatch, tmp_path):
    rows = [
        dict(text="假设有两条路线。", motion="compare", nodes=["发起", "审批", "完成"]),
        dict(text="核对交接。", asset="P2", motion="source", cue="交接"),
        dict(text="再核对一遍。", motion="inspect", asset="P4"),
    ]
    (tmp_path / "art.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 90"><rect width="160" height="90" fill="red"/></svg>'
    )
    pictures = [dict(id="P2", kind="原创 SVG", url="/media/art.svg")]
    monkeypatch.setattr(engine, "ask", lambda *args: json.dumps(rows))
    out = broadcast.direct(
        dict(mode="在线模型", article="两条路线", illustrations=pictures), {}, []
    )
    html, _, t, w, h = broadcast._document(
        "示例",
        out["script"],
        "ProdLab",
        "视频号",
        None,
        pictures,
        tmp_path,
        direction=out["direction"],
    )
    shots = broadcast.storyboard(out["script"], pictures, out["direction"])
    assert w < h and "data:image/svg+xml;base64" in html
    assert shots[0]["motion"] == "compare"
    assert shots[1]["url"] == pictures[0]["url"] and shots[1]["cue"] == "交接"
    assert shots[2]["end"] == pytest.approx(t, abs=0.001) and not shots[2]["asset"]
    assert shots[0]["end"] == shots[1]["start"]


@pytest.mark.parametrize(
    "element",
    ["<script/>", '<image href="https://invalid"/>', '<rect onload="alert(1)"/>'],
)
def test_reject_unsafe_layer(element, tmp_path):
    path = tmp_path / "art.svg"
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg">' + element + "</svg>")
    with pytest.raises(ValueError):
        broadcast._svg_image(path)


def test_revise():
    row = dict(text="原话", asset="P1", motion="flow")
    with pytest.raises(ValueError):
        broadcast.revise([row], [dict(text="前句。后句。", label="事实")])
    result = broadcast.revise([row], [dict(text="新句。", label="实验材料")])
    assert broadcast.storyboard("新句。", [], result)[0]["label"] == "实验材料"
    assert result[0]["asset"] == "P1" and row["text"] == "原话"
