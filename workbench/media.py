"""Offline editorial assets: a print cover and an animated, silent H.264 brief."""

import os
import re
from functools import lru_cache
from hashlib import blake2s
from math import cos, sin, tau
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont

# Paper, type, shadow, midtone and highlight.
_PALETTES = (
    ("#edf2ff", "#0e2157", "#2226ab", "#4672ff", "#89f5ed"),
    ("#e2f7f0", "#00373b", "#064967", "#00ad9d", "#defb79"),
    ("#fff1e6", "#452134", "#9c1a5e", "#ff5545", "#ffd864"),
    ("#f4eeff", "#271b50", "#4a18ab", "#9951f8", "#ffaeb9"),
    ("#e8f7ff", "#082743", "#1346a0", "#139bd9", "#82f0c8"),
)


@lru_cache(maxsize=80)
def _font(size):
    for filename, index in [
        (os.getenv("NEWSAI_CJK_FONT"), 0),
        ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2),
        ("C:/Windows/Fonts/msyhbd.ttc", 0),
    ]:
        if filename and Path(filename).is_file():
            return ImageFont.truetype(filename, size, index=index)
    raise RuntimeError("请通过 NEWSAI_CJK_FONT 指定中文字体文件")


def _fit(text, width, height, largest, smallest, max_lines):
    """Keep Latin words intact when possible, shrink before truncating."""
    tokens = re.findall(r"[A-Za-z0-9_.+-]+|.", text)
    for size in range(largest, smallest - 1, -1):
        font = _font(size)
        lines, current = [], ""
        for token in tokens:
            if current and font.getlength(current + token) > width:
                lines.append(current.rstrip())
                current = ""
            if font.getlength(token) > width:
                for char in token:
                    if font.getlength(current + char) > width:
                        lines.append(current)
                        current = ""
                    current += char
            else:
                current += token if current else token.lstrip()
            if len(lines) >= max_lines:
                break
        if current:
            lines.append(current)
        leading = round(size * 1.33)
        if len(lines) <= max_lines and leading * len(lines) <= height:
            break
    limit = min(max_lines, height // leading)
    if len(lines) > limit:
        lines = lines[:limit]
        while font.getlength(lines[-1] + "…") > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] += "…"
    return lines, font, leading


def _plain(text):
    text = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+|[*#`>]", "", text)
    return " ".join(text.split())


def _scenes(title, body):
    chunks = [line for line in body[:6000].splitlines() if line.strip()]
    if len(chunks) == 1:
        chunks = re.split(r"(?<=[。！？!?])|(?<=\.)\s+", chunks[0])
    scenes = [_plain(title[:240]) or "今日快讯"]
    for chunk in chunks:
        sentence = _plain(chunk).lstrip("- ")
        if (
            len(sentence) < 2
            or sentence in scenes
            or sentence.startswith(("来源", "原文链接"))
        ):
            continue
        scenes.append(sentence[:240])
        if len(scenes) == 5:
            break
    return scenes


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _knot(side, seed, phase, colors):
    """Depth-sort slices of a closed three-dimensional torus knot."""
    paper, _, shadow, mid, light = colors
    layer = Image.new("RGB", (side, side), paper)
    draw = ImageDraw.Draw(layer)
    angle = seed[1] / 255 * tau + phase
    slices = []
    turns = 3 if seed[2] % 2 else 5
    for i in range(240):
        t = tau * i / 240
        p = turns * t + phase
        radius = 2 + 0.79 * cos(p)
        z = sin(p)
        x = radius * cos(2 * t + angle)
        y = radius * sin(2 * t + angle)
        slices.append((z, x, y, t))
    for z, x, y, t in sorted(slices):
        r = (0.68 + 0.14 * z + 0.05 * sin(4 * t + phase)) * side / 7.3
        cx, cy = side * (0.5 + x / 7.3), side * (0.5 + y / 7.3)
        tint = 0.5 + 0.5 * sin(2 * t + angle)
        base = _mix(shadow, mid, 0.45 + 0.41 * z)
        color = _mix(base, light, 0.58 * tint * (0.66 + 0.34 * z))
        draw.ellipse(
            (cx - r, cy - r, cx + r, cy + r),
            fill=color,
            outline=_mix(color, shadow, 0.27),
            width=max(1, side // 530),
        )
    return layer


def _card(size, colors, brand, text, page, total):
    paper, ink, shadow, mid, _ = colors
    w, h = size
    vertical = w < h
    s = min(size) / 540
    frame = Image.new("RGB", size, paper)
    draw = ImageDraw.Draw(frame)
    margin = round((42 if vertical else 54) * s)
    y = round((105 if vertical else 58) * s)
    for n in range(3):
        offset = margin + round(n * 10 * s)
        dy = round((n - 1) * -4 * s)
        draw.rounded_rectangle(
            (offset, y - 8 * s + dy, offset + 6 * s, y + 8 * s + dy),
            radius=3 * s,
            fill=mid if n == 2 else shadow,
        )
    label = _plain(brand[:60]) or "NewsAI"
    labels, font, _ = _fit(
        label, round(325 * s), round(32 * s), round(19 * s), round(12 * s), 1
    )
    draw.text((margin + 38 * s, y), labels[0], font=font, anchor="lm", fill=ink)
    if total:
        draw.text(
            (w - margin, y),
            f"{page + 1:02} / {total:02}",
            font=_font(round(16 * s)),
            fill=shadow,
            anchor="rm",
        )

    width = round((428 if vertical else 448) * s)
    height = round((287 if vertical else 300) * s)
    large = round((49 if vertical else 54) * s) if page == 0 else round(39 * s)
    lines, font, leading = _fit(text, width, height, large, round(24 * s), 7)
    center = round((678 if vertical else 271) * s)
    for i, line in enumerate(lines):
        line_y = center + round((i - (len(lines) - 1) / 2) * leading)
        draw.text((margin, line_y), line, font=font, fill=ink, anchor="lm")
    if not total:
        draw.line(
            (margin, h - margin, margin + 48 * s, h - margin),
            fill=mid,
            width=round(5 * s),
        )
        draw.text(
            (margin + 64 * s, h - margin),
            "AI BRIEF",
            font=_font(round(15 * s)),
            anchor="lm",
            fill=ink,
        )
    return frame


def _render(path, title, body, brand, platform):
    import imageio_ffmpeg

    vertical = platform != "横屏"
    size = (540, 960) if vertical else (960, 540)
    fps = 24
    # Adapt reading pace as well as composition to the target feed.
    seconds = {"抖音": 3.5, "视频号": 4.5, "小红书": 4, "B站": 5}.get(platform, 4)
    frames_per_card = round(fps * seconds)
    scenes = _scenes(title, body)
    seed = blake2s(title.encode()).digest()
    colors = _palette(seed)
    writer = imageio_ffmpeg.write_frames(
        str(path),
        size,
        fps=fps,
        codec="libx264",
        quality=6,
        macro_block_size=1,
        output_params=[
            "-preset",
            "veryfast",
            "-threads",
            "2",
            "-movflags",
            "+faststart",
        ],
    )
    writer.send(None)
    try:
        for index, text in enumerate(scenes):
            card = _card(size, colors, brand, text, index, len(scenes))
            x, y, side = (70, 136, 380) if vertical else (506, 53, 432)
            for local_frame in range(frames_per_card):
                progress = (index + local_frame / frames_per_card) / len(scenes)
                frame = card.copy()
                knot = _knot(side * 3 // 2, seed, progress * tau, colors)
                frame.paste(
                    knot.resize((side, side), Image.Resampling.BILINEAR), (x, y)
                )
                draw = ImageDraw.Draw(frame)
                margin, py = (42, 848) if vertical else (54, 476)
                end = size[0] - margin if vertical else 474
                draw.line(
                    (margin, py, end, py), _mix(colors[0], colors[2], 0.16), width=4
                )
                draw.line(
                    (margin, py, margin + (end - margin) * progress, py),
                    colors[3],
                    width=4,
                )
                writer.send(frame.tobytes())
    finally:
        writer.close()


def _palette(seed):
    return [
        tuple(bytes.fromhex(color[1:])) for color in _PALETTES[seed[0] % len(_PALETTES)]
    ]


def _cover_lines(text, width, height, largest, smallest, max_lines):
    """Balance headline lines without sacrificing type size or splitting Latin names."""
    lines, font, leading = _fit(text, width, height, largest, smallest, max_lines)
    if len(lines) < 2:
        return lines, font, leading

    def penalty(candidate):
        lengths = [font.getlength(line) for line in candidate]
        punctuation = sum(
            line.startswith(tuple("。，！？：、）》”")) for line in candidate
        )
        return punctuation, max(lengths) - min(lengths)

    best = penalty(lines)
    for pct in range(95, 49, -5):
        alt, _, _ = _fit(
            text, width * pct // 100, height, font.size, font.size, max_lines
        )
        if (
            len(alt) != len(lines)
            or "…" in alt[-1]
            or "".join(alt).replace(" ", "") != "".join(lines).replace(" ", "")
        ):
            continue
        score = penalty(alt)
        if score < best:
            lines, best = alt, score
    return lines, font, leading


def poster(path: Path, title: str, body: str, brand: str, style=None):
    from . import profile

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if style or brand.startswith("ProdLab"):
        style = style or profile.visual({"name": brand})
        w, h = style["width"], style["height"]
        im = Image.new("RGB", (w, h), style["paper"])
        d = ImageDraw.Draw(im)
        ink = style["ink"]
        u = min(w, h)
        m = round(u * 0.075)
        size = round(u * 0.10)
        x = m
        if style["logo"]:
            with Image.open(Path(__file__).parent / "static/prodlab.png") as logo:
                im.paste(logo.convert("RGB").resize((size, size)), (m, m))
            x += size + m // 3
        name, _, tag = brand.partition("｜")
        if style["cut"]:
            cut = round(u * 0.19)
            d.polygon([(w, 0), (w, cut), (w - cut, cut)], fill=style["accent"])
        for text, y, start, limit in [
            (name, m + size // 6, x, 0.052),
            (tag, h - m - size // 2, m, 0.04),
        ]:
            lines, font, _ = _fit(
                text, w - start - 3 * m, size, round(u * limit), 14, 1
            )
            if lines:
                d.text((start, y), lines[0], font=font, fill=ink)
        lines, font, dy = _cover_lines(
            _plain(title).split("｜")[-1],
            w - 2 * m,
            int(h * 0.5),
            round(u * 0.106),
            18,
            7,
        )
        for i, line in enumerate(lines):
            d.text(
                (m, h // 2 - len(lines) * dy // 2 + i * dy), line, font=font, fill=ink
            )
        d.rectangle((m, h - 3 * m, w - m, h - 3 * m + max(2, u // 270)), fill=ink)
        im.save(path)
        return
    seed = blake2s(title.encode()).digest()
    colors = _palette(seed)
    frame = _card((1920, 1080), colors, brand, _scenes(title, body)[0], 0, 0)
    frame.paste(_knot(864, seed, 0, colors), (1012, 106))
    frame.save(path, format="PNG")


def video_covers(folder, title, brand, style, portrait=True):
    """Keep the headline centered in each crop, without stretching the print cover."""
    from . import profile

    palette = style or profile.visual({"name": brand})
    files = {}
    for key, (width, height) in {
        "cover": (1080, 1920) if portrait else (1920, 1080),
        "social": (1080, 1440),
        "wechat": (1410, 600),
    }.items():
        path = folder / (key + ".png")
        poster(path, title, "", brand, dict(palette, width=width, height=height))
        files[key] = path
    return files


def video(path: Path, title: str, body: str, brand: str, platform: str = "原片"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{uuid4().hex}.mp4")
    try:
        _render(temp, title, body, brand, platform)
        if not temp.exists() or temp.stat().st_size < 1024:
            raise RuntimeError("视频编码失败")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
