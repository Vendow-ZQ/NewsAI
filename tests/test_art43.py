"""Offline tests for the editorial image pool."""

import io
import json

from PIL import Image

from workbench import art, engine


def sample(article):
    return {
        "topic": "流程",
        "article": article,
        "tracking": {"topic": "流程"},
        "mode": "在线模型",
        "references": [{"title": "Flow", "url": "https://example.org/report"}],
    }


def image_bytes(color):
    out = io.BytesIO()
    Image.new("RGB", (440, 230), color).save(out, "PNG")
    return out.getvalue()


def test_distinct_figures_same_page_dedup_and_reject(tmp_path, monkeypatch):
    calls = []
    page = """<main><figure><img src="/a.png" alt="booking flow"><figcaption>booking preview in October</figcaption></figure>
    <img data-srcset="/b.png 1x, /large.png 2x" alt="payment screen">
    <img src="/clone.png" alt="workflow diagram">
    <img src="/mascot.png" alt="Cartoon mascot of the workflow">
    <img src="/rejected.png" alt="final screen">
    <footer><img src="/ad.png"></footer></main>"""

    def get(url, deadline):
        calls.append(url)
        if url.endswith("/report"):
            return url, "text/html", page.encode()
        return (
            url,
            "image/png",
            image_bytes("red" if url.endswith("/large.png") else "blue"),
        )

    def ask(prompt, inputs):
        assert len(inputs["catalog"][1]) == 5
        assert "October" in inputs["catalog"][1][1]
        return json.dumps(
            {"pictures": [{"paragraph": i, "ref": 1, "image": i} for i in range(1, 6)]}
        )

    monkeypatch.setenv("NEWSAI_OFFLINE", "0")
    monkeypatch.setattr(art, "_get", get)
    monkeypatch.setattr(engine, "ask", ask)
    article = (
        "预约 booking [1]\n支付 payment [1]\n流程 workflow [1]\n吉祥物 [1]\nfinal [1]"
    )
    job = sample(article)
    job["rejected_sources"] = ["https://example.org/rejected.png"]
    rows = art.illustrate(job, tmp_path)
    assert [r["paragraph"] for r in rows] == [1, 2]
    assert [r["source"].split("/")[-1] for r in rows] == ["a.png", "large.png"]
    assert len(list(tmp_path.glob("*.png"))) == 2
    assert calls.count(job["references"][0]["url"]) == 1
    assert all(not u.endswith(("mascot.png", "rejected.png")) for u in calls)


def test_screenshot_needs_exact_proof(tmp_path, monkeypatch):
    monkeypatch.setenv("NEWSAI_OFFLINE", "0")
    quotation = "A customer has explicitly approved the booking."
    article = "预约提交 [1]\n同单重试 [1]"
    job = sample(article)
    job["proof"] = [{"ref": 1, "quote": quotation}]
    monkeypatch.setattr(
        art, "_get", lambda u, t: (u, "text/html", b"<main>no picture</main>")
    )
    monkeypatch.setattr(
        engine,
        "ask",
        lambda *_: json.dumps(
            {
                "pictures": [
                    {
                        "paragraph": 1,
                        "ref": 1,
                        "image": 0,
                        "excerpt": "Unsupported text which should never be used.",
                    },
                    {"paragraph": 2, "ref": 1, "image": 0, "excerpt": quotation},
                ]
            }
        ),
    )
    captured = []

    def shot(landing, body, files, deadline, excerpt):
        captured.append(excerpt)
        return "/media/shot.png", landing, "公开网页截图（原文段落） · " + excerpt

    monkeypatch.setattr(art, "_snapshot", shot)
    rows = art.illustrate(job, tmp_path)
    assert captured == [quotation]
    assert [(r["paragraph"], r["kind"]) for r in rows] == [(2, "网页截图")]


def test_long_article_allows_ten_distinct_images(tmp_path, monkeypatch):
    monkeypatch.setenv("NEWSAI_OFFLINE", "0")
    monkeypatch.setattr(
        art,
        "_assignment",
        lambda *_: {
            "pictures": [{"paragraph": i, "ref": 1, "image": i} for i in range(1, 11)]
        },
    )

    def fetch(*args):
        src = f"https://example.org/{args[8]}.png"
        return "/media/file.png", src, "正文内嵌图"

    monkeypatch.setattr(art, "_evidence", fetch)
    job = sample("\n".join("案例" * 180 + " [1]" for i in range(12)))
    rows = art.illustrate(job, tmp_path)
    assert len(rows) == len({x["source"] for x in rows}) == 10
