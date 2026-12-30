"""Review same-revision evidence, narration, timing and decoded output."""

from pathlib import Path
import re
import subprocess

import imageio_ffmpeg
from PIL import Image, ImageStat, ImageChops
from . import engine


def frames(j, files):
    clip = files / Path(j["video"]).name
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    meta = next(imageio_ffmpeg.read_frames(str(clip)))
    duration = meta["duration"]
    shots = j.get("storyboard") or []
    n = min(16, max(1, len(shots)))
    pts = []
    for i, s in enumerate(shots[:n]):
        a, b = s.get("start"), s.get("end")
        pos = (
            (a + b) / 2
            if isinstance(a, (int, float))
            and isinstance(b, (int, float))
            and 0 <= a < b <= duration + 0.5
            else duration * (i + 0.5) / n
        )
        pts.append(
            max(0, min(round(pos * meta["fps"]), int(duration * meta["fps"]) - 2))
        )
    if not pts:
        pts = [0]
    if len(set(pts)) != len(pts) or pts != sorted(pts):
        pts = [round(duration * (i + 0.5) * meta["fps"] / n) for i in range(n)]
    w, h = (216, 384) if meta["size"][1] > meta["size"][0] else (320, 180)
    filt = "select=" + "+".join(f"eq(n\\,{x})" for x in pts) + f",scale={w}:{h}"
    cmd = [
        exe,
        "-v",
        "error",
        "-nostdin",
        "-i",
        str(clip),
        "-vf",
        filt,
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-",
    ]
    raw = subprocess.run(cmd, timeout=75, capture_output=True, check=True).stdout
    size = w * h * 3
    if len(raw) != size * n:
        raise ValueError("分镜抽帧不完整，请核对时长")
    cols = min(3, n)
    sheet = Image.new(
        "RGB", (cols * (w + 4) - 4, (h + 4) * ((n + cols - 1) // cols) - 4), "#d5dce5"
    )
    warnings = []
    prev = None
    for i in range(n):
        im = Image.frombytes("RGB", (w, h), raw[i * size : (i + 1) * size])
        sheet.paste(im, (i % cols * (w + 4), i // cols * (h + 4)))
        gray = im.convert("L").crop((0, h * 24 // 180, w, h * 141 // 180))
        if ImageStat.Stat(gray).stddev[0] < 2:
            warnings.append(f"镜头 {i + 1} 中部接近空白")
        if (
            prev is not None
            and ImageStat.Stat(ImageChops.difference(gray, prev)).mean[0] < 1
        ):
            warnings.append(f"镜头 {i + 1} 与前镜画面近似，请核对")
        prev = gray
    path = clip.with_suffix(".review.jpg")
    sheet.save(path, quality=91)
    volume = None
    if j.get("audio"):
        log = subprocess.run(
            [
                exe,
                "-hide_banner",
                "-nostdin",
                "-i",
                str(clip),
                "-vn",
                "-af",
                "volumedetect",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            timeout=45,
        ).stderr
        m = re.search(rb"mean_volume: ([-.0-9]+) dB", log)
        if m:
            volume = float(m[1])
            if volume < -45:
                warnings.append("口播电平过低，需试听")
    return dict(
        sheet="/media/" + path.name,
        seconds=round(duration, 2),
        samples=n,
        volume=volume,
        warnings=warnings,
    )


def evidence(j):
    """Record verifiable provenance separately from editorial judgment."""
    sources = {r["ref"]: r for r in j.get("research", [])}
    lines = [line.strip() for line in j["article"].splitlines() if line.strip()]
    quotes = {
        p["ref"]
        for p in j.get("proof", [])
        if p.get("quote")
        and p["quote"] in (sources.get(p["ref"], {}).get("text") or "")
    }
    rows, warnings = [], []
    for n, line in enumerate(lines, 1):
        ids = sorted(set(map(int, re.findall(r"\[(\d+)\]", line))))
        pics = [p for p in j.get("illustrations", []) if p.get("paragraph") == n]
        if not ids and not pics and (line.startswith("#") or not j.get("tracking")):
            continue
        original = [k for k in ids if sources.get(k, {}).get("mode") == "原文节选"]
        summary = [k for k in ids if sources.get(k, {}).get("mode") == "检索摘要"]
        if sources and any(k not in sources for k in ids):
            warnings.append(f"第{n}段引用未读材料")
        if summary and not original and re.search(r"“[^”]{8,}”", line):
            warnings.append(f"第{n}段仅有摘要，请核对直接引语")
        numbers = set(
            re.findall(
                r"\d+(?:\.\d+)?%", re.sub(r"\[\d+\]", "", line).replace("％", "%")
            )
        )
        texts = " ".join(sources.get(k, {}).get("text") or "" for k in ids)
        missing = numbers - set(
            re.findall(r"\d+(?:\.\d+)?%", texts.replace("％", "%").replace(" %", "%"))
        )
        if missing and sources:
            warnings.append(
                f"第{n}段材料未匹配 {'、'.join(sorted(missing))}，请核对口径或计算依据"
            )
        for p in pics:
            if p.get("ref") and p["ref"] not in ids:
                warnings.append(f"第{n}段配图来源与本段引用不一致")
            if p.get("match") and p["match"] not in line:
                warnings.append(f"第{n}段配图关键词已变化，请核对图文关系")
        rows.append(
            dict(
                paragraph=n,
                refs=ids,
                original=original,
                summary=summary,
                quoted=sorted(quotes.intersection(original)),
                images=len(pics),
            )
        )
    return rows, warnings


def findings(j):
    checks = []
    refs = j.get("references", [])
    ids = sorted(set(map(int, re.findall(r"\[(\d+)\]", j["article"]))))
    if j.get("tracking") and not ids:
        checks.append("正文无可定位的来源编号")
    if any(i < 1 or i > len(refs) for i in ids):
        checks.append("正文引用超出来源范围")
    if j.get("illustrations") and not any(s.get("url") for s in j["storyboard"]):
        checks.append("没有分镜复用配图")
    for i, s in enumerate(j["storyboard"], 1):
        line = s.get("text", "")
        if re.search("未核实|尚待|未经|据称|仍要查|假设|不代表", line):
            title = s.get("quote") or s.get("headline")
            if (
                title
                and title != line
                and not re.search("未核实|尚待|未经|据称|仍要查|假设|不代表", title)
            ):
                checks.append(f"镜头 {i} 的主文案可能遗漏限定语")
    return checks


def review(j, account, memories):
    audit = j["audit"]
    audit["warnings"].extend(findings(j))
    payload = {
        k: j.get(k)
        for k in (
            "topic",
            "brief",
            "references",
            "research",
            "proof",
            "article",
            "script",
            "storyboard",
            "illustrations",
            "audit",
            "prior_review",
            "feedback",
        )
    }
    payload.update(
        guide=account.get("markdown", account.get("name")), memories=memories[:10]
    )
    answer = engine.ask(
        """你是 ProdLab 的签发编辑小审。用中文输出可执行的审稿意见，限 500 字纯文本。首行给建议通过、建议修改或需补证及具体理由。分成事实、配图、视频三项，按严重度指出具体编号和可执行修正，避免套话。逐一比对数字、日期、主张与标号对应的 references（从1开始）、research 原文节选、proof；材料不足的结论降级，不把摘要当全文，不把假设当实测。查图源和授权缺口、口播与分镜动作或限定语冲突，留意 audit 警报。若有前次意见，核查是否解决。只收到文本、元数据与程序检测值，不能声称看过画面、听过音频或打开链接。不得复述整篇正文。""",
        payload,
    )
    summary = f"本地检查 · {audit['seconds']:g} 秒 · 抽检 {audit['samples']} 帧"
    if audit["volume"] is not None:
        summary += f" · 平均音量 {audit['volume']} dBFS"
    return answer + "\n\n" + summary + "\n" + "\n".join(audit["warnings"])
