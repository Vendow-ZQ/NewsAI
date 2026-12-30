"""Provider adapters. No sharing of API credentials between providers."""

import base64
import binascii
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from .transport import system_proxy
import imageio_ffmpeg


def settings():
    return {
        "deepseek": bool(os.getenv("DEEPSEEK_SEARCH_API_KEY")),
        "image": all(
            os.getenv(k) for k in ("IMAGE_BASE_URL", "IMAGE_API_KEY", "IMAGE_MODEL")
        ),
        "voiceName": os.getenv("DEEPSEEK_TTS_VOICE") or "stella",
        "cloudVoice": bool(os.getenv("DEEPSEEK_TTS_API_KEY")),
        "localVoice": bool(shutil.which("say")),
    }


def plain(value):
    return html.unescape(re.sub("<[^>]+>", "", str(value or ""))).strip()


def search(query, provider):
    if provider == "deepseek":
        endpoint = "https://api.deepseek.com/v1/tools/search"
        key = os.getenv("DEEPSEEK_SEARCH_API_KEY")
        params = {"query": query, "count": 6, "need_content": True}
    else:
        raise ValueError("仅支持 DeepSeek 搜索")
    if not key:
        raise ValueError("请先填写 client.env 中相应的搜索密钥并重启")
    r = httpx.post(
        endpoint,
        proxy=system_proxy(endpoint),
        json=params,
        headers={"Authorization": "Bearer " + key},
        timeout=25,
    )
    r.raise_for_status()
    data = r.json()
    items = data["results"]
    results = []
    for item in items:
        d = json.loads(item) if isinstance(item, str) else item
        link = d.get("url", "")
        if not link.startswith(("https://", "http://")) or not d.get("title"):
            continue
        snippet = plain(d.get("summary") or d.get("passage") or d.get("snippet"))
        body = plain(d.get("content"))
        results.append(
            dict(
                url=link,
                title=plain(d["title"])[:480],
                source=plain(
                    d.get("site_name") or d.get("site") or urlsplit(link).hostname
                ),
                date=plain(d.get("date"))[:10],
                summary=(body or snippet)[:3800],
                snippet=(snippet or body)[:160],
                provider=provider,
            )
        )
    return results[:8]


def decode(data):
    if not isinstance(data, str) or len(data) > 22_400_000:
        raise ValueError("文件不能超过 16 MB")
    try:
        return base64.b64decode(data, validate=True)
    except binascii.Error:
        raise ValueError("文件格式无效") from None


def save_voice(files, data):
    # Decode only common audio/video containers, forbid network and playlist demuxers.
    name = uuid.uuid4().hex + ".mp3"
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder) / "in"
        src.write_bytes(data)
        out = Path(folder) / "out.mp3"
        proc = subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-v",
                "error",
                "-nostdin",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                "wav,mp3,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,ogg,aiff,aac",
                "-i",
                str(src),
                "-map",
                "0:a:0",
                "-map_metadata",
                "-1",
                "-vn",
                "-t",
                "301",
                "-ac",
                "1",
                "-ar",
                "44100",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "128k",
                str(out),
            ],
            capture_output=True,
            timeout=40,
        )
        if proc.returncode or not out.exists() or out.stat().st_size < 1200:
            raise ValueError("录音无效，请换用 WAV、M4A、WebM 或 MP3")
        meta = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(out)], capture_output=True
        ).stderr.decode(errors="replace")
        m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", meta)
        if not m or not 1 <= int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) <= 300:
            raise ValueError("请使用 1 秒到 5 分钟的配音")
        shutil.copyfile(out, files / name)
    return "/media/" + name


CLOUD_MODES = ("ai", "ai-stella", "ai-tide")


def voice(files, script, mode):
    if mode == "self":
        return ""
    if mode in CLOUD_MODES:
        key = os.getenv("DEEPSEEK_TTS_API_KEY")
        if not key:
            raise ValueError("请配置 DEEPSEEK_TTS_API_KEY")
        r = httpx.post(
            "https://api.deepseek.com/v1/tools/tts",
            proxy=system_proxy("https://api.deepseek.com"),
            headers={"Authorization": "Bearer " + key},
            json={
                "text": script,
                "format": "wav",
                "voice_id": settings()["voiceName"] if mode == "ai" else mode[3:],
            },
            timeout=90,
        )
        r.raise_for_status()
        return save_voice(files, r.content)
    if mode != "system" or not shutil.which("say"):
        raise ValueError("本机没有 macOS say，选择自行配音或配置云端语音")
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "narration.aiff"
        subprocess.run(
            [
                "say",
                "-v",
                os.getenv("NEWSAI_MAC_VOICE") or "Tingting",
                "-r",
                "192",
                "-o",
                str(out),
                "-f",
                "-",
            ],
            input=script.replace("[[", "").encode(),
            capture_output=True,
            check=True,
            timeout=60,
        )
        return save_voice(files, out.read_bytes())
