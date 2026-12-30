import pytest

from workbench import sync42

np = pytest.importorskip("numpy")


def test_units():
    line = "“问”OpenAI 4.2 怎么看？"
    pieces = sync42._units(line)
    assert [x[0] for x in pieces] == ["问", "OpenAI", "4.2", "怎", "么", "看"]
    assert "".join(x[1] for x in pieces) == line


def fixture(monkeypatch, ids):
    logits = np.full((len(ids), 5), -10, dtype=np.float32)
    logits[np.arange(len(ids)), ids] = 0
    monkeypatch.setattr(
        sync42,
        "_logits",
        lambda audio: (
            {"声": 1, "音": 2, "时": 3, "间": 4},
            len(ids) * 0.06,
            0.06,
            iter([logits.copy()]),
        ),
    )
    monkeypatch.setattr(sync42, "MODEL", MockModel())


class MockModel:
    def __truediv__(self, name):
        return self

    def is_file(self):
        return True


def test_ctc_peak_and_gap(monkeypatch):
    fixture(monkeypatch, [0, 1, 0, 2, 0, 0, 0, 3, 0, 4, 0])
    rows = sync42.align(["声音，", "时间。"], "test")
    assert rows[0]["coverage"] == 1 and rows[0]["method"] == "SenseVoice CTC"
    assert rows[0]["end"] == rows[1]["start"]
    assert rows[1]["end"] == pytest.approx(0.66)
    assert rows[1]["chars"][0]["start"] == pytest.approx(0.395)
    assert rows[1]["chars"][0]["start"] - rows[0]["chars"][1]["start"] > 0.20


def test_ctc_doubled_character(monkeypatch):
    fixture(monkeypatch, [1, 0, 1, 0, 2, 0])
    rows = sync42.align(["声声音"], "test")
    assert [x["text"] for x in rows[0]["chars"]] == list("声声音")


def test_reject_mismatch(monkeypatch):
    fixture(monkeypatch, [0, 1, 0, 2, 0, 1, 0, 2, 0])
    assert sync42.align(["时间时间"], "test") == []


def test_missing_model(monkeypatch, tmp_path):
    monkeypatch.setattr(sync42, "MODEL", tmp_path)
    assert sync42.align(["没有模型"], "test") == []
