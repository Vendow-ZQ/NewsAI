"""Local checks for the same revision of the article, artwork and narration."""

import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import imageio_ffmpeg
from PIL import Image


def inspect(j, files):
    def path(url):
        return files / Path(url).name

    if not j.get("article", "").strip() or not j.get("script", "").strip():
        raise ValueError("缺少正文或口播")
    pictures = j.get("illustrations", [])
    ready = {r["url"] for r in pictures if r.get("url")}
    for url in [j["poster"], *ready]:
        file = path(url)
        if file.suffix == ".svg":
            ET.parse(file)
        else:
            with Image.open(file) as im:
                im.verify()
    shots = j.get("storyboard", [])
    reused = [s["url"] for s in shots if s.get("url")]
    if not set(reused) <= ready:
        raise ValueError("分镜仍使用旧配图，请重新制作视频")
    clip = path(j["video"])
    if not path(j["animation"]).is_file():
        raise ValueError("缺少动画源文件")
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-i",
        str(clip),
        "-map",
        "0:v:0",
    ]
    if j.get("audio"):
        cmd.extend(["-map", "0:a:0"])
    check = subprocess.run(cmd + ["-f", "null", "-"], capture_output=True, timeout=60)
    if check.returncode or not clip.stat().st_size:
        raise ValueError("视频或音轨解码失败")
    return dict(
        version=len(j.get("history", [])),
        images=len(ready),
        missing=[r["paragraph"] for r in pictures if not r.get("url")],
        shots=len(shots),
        reused=len(reused),
        audio=bool(j.get("audio")),
        video="解码通过",
    )
