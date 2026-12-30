"""Loopback-only NewsAI workbench. Each job checkpoints at stage boundaries."""

import asyncio
import mimetypes

mimetypes.add_type("audio/mp4", ".m4a")
mimetypes.add_type("audio/mpeg", ".mp3")
import json
import os
import sqlite3
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlsplit

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from langgraph.graph import StateGraph, START, END

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / "client.env")
from . import (
    meter,
    media_review,
    qa41,
    revision42,
    tracker,
    feed,
    profile,
    engine,
    media,
    services,
    art,
    broadcast,
)

DATA = Path(os.environ.get("NEWSAI_DATA", ROOT / "data" / "v4"))
FILES = DATA / "media"
FILES.mkdir(parents=True, exist_ok=True)
db = sqlite3.connect(DATA / "newsai.sqlite", check_same_thread=False)
db.execute("pragma journal_mode=WAL")
db.execute("create table if not exists kv(k text primary key, v text not null)")
db.execute("create table if not exists jobs(id text primary key, body text not null)")
db.execute("create table if not exists trash(id text primary key, body text not null)")
db.execute("create table if not exists traces(job text, run text, body text)")
db.execute("create index if not exists trace_run on traces(job,run)")
refreshing = threading.Lock()
lock = threading.RLock()
pool = ThreadPoolExecutor(max_workers=3)
revision = time.time_ns()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)
DEFAULT = dict(
    name="未来编辑部",
    persona="面向科技从业者的独立 AI 编辑",
    audience="产品经理、开发者与创作者",
    tone="清晰、克制、有具体例子",
)
NAMES = dict(
    coordinate="小改",
    rewrite="小文",
    trend="小哨",
    topic="小编",
    article="小文",
    poster="小图",
    script="小播",
    review="小审",
    edit="小改",
    distribution="小发",
    analysis="小数",
)
PLATFORMS = ["小红书", "抖音", "视频号", "B站"]
RUN = "运行中"


@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        return JSONResponse({"detail": "仅允许同源访问"}, 403)
    if request.method == "POST" and not request.headers.get(
        "content-type", ""
    ).startswith("application/json"):
        return JSONResponse({"detail": "需要 JSON"}, 415)
    return await call_next(request)


def check(ok, msg="任务已更新，请刷新后重试"):
    if not ok:
        raise HTTPException(409, msg)


def get(k, default=None):
    row = db.execute("select v from kv where k=?", (k,)).fetchone()
    return json.loads(row[0]) if row else default


def put(k, v):
    global revision
    with lock, db:
        db.execute(
            "insert or replace into kv values(?,?)",
            (k, json.dumps(v, ensure_ascii=False)),
        )
        revision += 1


def job(key):
    row = db.execute("select body from jobs where id=?", (key,)).fetchone()
    check(row, "任务不存在")
    return json.loads(row[0])


def save(j):
    global revision
    j["version"] = j.get("version", 0) + 1
    j["updated"] = datetime.now().isoformat(timespec="seconds")
    with lock, db:
        if not j.get("active"):
            _live_metrics.pop(j["id"], None)
        db.execute(
            "insert into jobs values(?,?) on conflict(id) do update set body=excluded.body",
            (j["id"], json.dumps(j, ensure_ascii=False)),
        )
        revision += 1


def event(j, agent, msg, metrics=None):
    j["events"].insert(
        0,
        dict(
            time=datetime.now().isoformat(timespec="seconds"),
            agent=agent,
            msg=msg,
            metrics=metrics,
        ),
    )


@app.get("/api/trace/{key}/{run}")
def read_trace(key: str, run: str):
    with lock:
        job(key)
        return [
            json.loads(r[0])
            for r in db.execute(
                "select body from traces where job=? and run=? order by rowid",
                (key, run),
            )
        ]


_live_metrics = {}


def state_job(body):
    j = json.loads(body)
    current = _live_metrics.get(j["id"])
    if current and j["status"] == RUN and j.get("active"):
        run, metrics = current
        if next((e["trace"] for e in j["events"] if e.get("trace")), None) == run:
            j["live_metrics"] = metrics
    return j


def begin_trace(j, stage):
    key = j["id"]
    run = uuid.uuid4().hex
    j["events"][0]["trace"] = run

    def write(row):
        global revision
        with lock, db:
            db.execute(
                "insert into traces values(?,?,?)",
                (key, run, json.dumps(row, ensure_ascii=False)),
            )
            _live_metrics[key] = (run, meter.snapshot())
            revision += 1

    meter.bind(write)
    meter.trace(
        "读取任务",
        stage=stage,
        account=j["account"]["name"],
        memories=len(j.get("memories", [])),
        hits=len(j.get("hits", [])),
        topic=j.get("topic"),
    )


def record_output(out):
    for field in (
        "selection",
        "topic",
        "article",
        "poster",
        "script",
        "video",
        "audio",
        "animation",
        "video_cover",
        "wechat_cover",
        "social_cover",
        "review",
        "revision_notes",
        "distribution",
        "analysis",
    ):
        if out.get(field):
            meter.trace("保存产物", field=field, output=out[field])
    for item in out.get("illustrations", []):
        meter.trace(
            "配图定位",
            **{
                k: item.get(k)
                for k in ("paragraph", "url", "source", "origin", "reason", "kind")
            },
        )
    for i, shot in enumerate(out.get("storyboard") or [], 1):
        meter.trace(
            "分镜",
            result=f"第 {i} 镜 · {shot.get('start', '—')}–{shot.get('end', '—')} 秒",
            **{
                k: shot.get(k) for k in ("text", "asset", "chart", "method", "coverage")
            },
            motion=shot.get("action"),
        )
    if out.get("audit"):
        a = out["audit"]
        meter.trace(
            "视频检测",
            **{
                k: a.get(k)
                for k in ("seconds", "samples", "volume", "warnings", "sheet")
            },
        )


def initialize():
    with lock:
        if get("trends") is None:
            put("trends", engine.sample_trends())
        for (row,) in db.execute("select body from jobs").fetchall():
            j = json.loads(row)
            if j["status"] == RUN:
                if j.get("phase") == "media":
                    j.update(
                        status=j["before_media"],
                        active=[],
                        agent="",
                        phase="",
                        error="素材生成中断，原版本已保留",
                    )
                    save(j)
                    continue
                j.update(status="已暂停", active=[], agent="")
                event(j, "系统", "服务重新启动，等待恢复")
                save(j)


initialize()


@app.get("/api/guide/{index}")
def reference(index: int):
    from fastapi.responses import PlainTextResponse

    if not 0 <= index < len(profile.DOCS):
        raise HTTPException(404)
    path = profile.LAB / profile.DOCS[index]
    if not path.is_file():
        raise HTTPException(404)
    return PlainTextResponse(path.read_text(encoding="utf8"))


@app.get("/api/wechat/{key}/{fmt}")
def wechat_file(key: str, fmt: str, request: Request):
    from fastapi.responses import Response
    from . import wechat

    with lock:
        j = job(key)
    check(fmt in ("md", "zip") and j.get("article"), "当前没有可导出的稿件")
    base = str(request.base_url).rstrip("/") if fmt == "md" else ""
    try:
        content = wechat.export(j, FILES, base)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(
        content,
        media_type="text/markdown" if base else "application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="wechat-{key}.{fmt}"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/api/state")
def state():
    with lock:
        return dict(
            revision=str(revision),
            services=services.settings(),
            mode=engine.mode(),
            account=get("account", DEFAULT),
            guide=profile.render(profile.source(get("account", DEFAULT))),
            modelInfo=profile.model_info(),
            memories=get("memories", []),
            trends=get("trends", []),
            feed=get("feed", {}),
            tracker=dict(
                tracker.DEFAULTS,
                today=tracker.today().isoformat(),
                xapi=bool(os.getenv("X_BEARER_TOKEN")),
            ),
            visual=profile.visual(profile.snapshot(get("account", DEFAULT))),
            trash=[
                dict(id=j["id"], title=j["topic"] or j["title"], version=j["version"])
                for (body,) in db.execute("select body from trash order by rowid desc")
                for j in [json.loads(body)]
            ],
            jobs=[
                state_job(r[0])
                for r in db.execute("select body from jobs order by rowid desc")
            ],
        )


@app.get("/api/events")
async def events(request: Request):
    async def stream():
        last = None
        while not await request.is_disconnected():
            if revision != last:
                last = revision
                yield f"data: {last}\n\n"
            await asyncio.sleep(0.35)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )


def asset(j, kind, *args):
    filename = (
        j["id"] + "-" + uuid.uuid4().hex + (".png" if kind == "poster" else ".mp4")
    )
    fn = media.poster if kind == "poster" else broadcast.render
    meter.trace("渲染封面" if kind == "poster" else "渲染视频", file=filename)
    fn(
        FILES / filename,
        j["topic"] or j["title"],
        *args,
        style=profile.visual(j["account"]),
        **({"direction": j.get("direction")} if kind == "video" else {}),
    )
    if not (FILES / filename).stat().st_size:
        raise RuntimeError("未生成媒体文件")
    return "/media/" + filename


def render_clip(j, script, audio, platform="原片"):
    path = FILES / Path(audio).name if audio else None
    return asset(
        j,
        "video",
        script,
        j["account"]["name"],
        platform,
        path,
        j.get("illustrations", []),
    )


def scene_set(j, script, mode, recording=""):
    meter.trace("读取录音" if recording else "配音", mode=mode, length=len(script))
    audio = recording or services.voice(FILES, script, mode)
    from .film42 import check_dates

    check_dates(j)
    video = render_clip(j, script, audio)
    return dict(
        storyboard=broadcast.storyboard(
            script, j.get("illustrations", []), direction=j.get("direction")
        ),
        direction=j.get("direction") or [],
        audio=audio,
        video=video,
        animation=video[:-4] + ".html",
        **{
            k: video[:-4] + suffix
            for k, suffix in (
                ("video_cover", ".cover.png"),
                ("social_cover", ".social.png"),
                ("wechat_cover", ".wechat.png"),
            )
            if (FILES / (Path(video).stem + suffix)).is_file()
        },
        voice_mode=mode,
    )


def platforms(j, video, audio):
    # All three vertical outlets use the same visual timeline and spoken text.
    if j.get("video_cover"):
        return dict.fromkeys(PLATFORMS, video)
    portrait = render_clip(j, j["script"], audio, "抖音")
    return {name: video if name == "B站" else portrait for name in PLATFORMS}


def local_check_only(j):
    # Keep the review budget on the story, including manual edits and re-dubs.
    return j.get("pipeline") == "4.2" and bool(j.get("review_log"))


@meter.measured
def step(key, stage):
    name = "小播" if stage == "reuse" else NAMES[stage]
    with lock:
        j = job(key)
        j["active"].append(name)
        j["agent"] = "、".join(j["active"])
        if stage == "review" and local_check_only(j):
            name = "系统"
            j["active"][-1] = name
            j["agent"] = name
        event(j, name, "开始媒体校验" if name == "系统" else "开始" + LABEL[stage])
        begin_trace(j, stage)
        save(j)
        account, memories = j["account"], j["memories"]
    brand = account["name"]
    out = {}
    if stage == "trend":
        if not j["title"].strip():
            raise ValueError("缺少热点标题")
        out["trend"] = j["title"]
        if j.get("tracking"):

            def progress(stats):
                with lock:
                    task = job(key)
                    task["coverage"] = stats
                    save(task)

            hits, refs = tracker.collect(j["tracking"], account, progress)
            if not hits:
                raise ValueError(
                    "所选时段未取得可核实日期的相关结果，请检查各渠道状态或修改范围"
                )
            out.update(
                hits=hits,
                references=refs,
                url=refs[0]["url"],
                summary=j["title"]
                + "。范围含首尾日期，按东八区统计。依据候选来源撰写热点追踪报道，按事件合并，同一项目只讲一次。",
            )
        elif j.get("search_provider"):
            out["references"] = services.search(j["title"], j["search_provider"])[:4]
    elif stage in ("coordinate", "rewrite"):
        if j["mode"] != engine.mode():
            raise RuntimeError("模型模式发生变化，请恢复配置")
        out.update(
            revision42.coordinate(j) if stage == "coordinate" else revision42.rewrite(j)
        )
        if out.get("topic") and out["topic"] != j["topic"]:
            out["cover_changed"] = True
    elif stage == "reuse":
        out.update(
            scene_set(j, j["script"], j.get("voice_mode", "self"), j.get("audio", ""))
        )
    elif stage == "poster":
        targets = set(j.get("repair_pictures", []))
        if not targets or j.get("cover_changed"):
            out["poster"] = asset(j, "poster", j["article"], brand)
        if j.get("cover_changed") and "poster" not in j.get("revision_notes", {}):
            out["illustrations"] = j["illustrations"]
        else:
            pics = art.illustrate(j, FILES)
            if targets:
                fixed = {
                    r["paragraph"]: r
                    for r in pics
                    if r.get("paragraph") in targets and r.get("url")
                }
                if set(fixed) != targets:
                    raise ValueError("指定配图未能替换，保留旧图供人工核对")
                pics = [
                    r for r in j["illustrations"] if r.get("paragraph") not in targets
                ]
                pics = sorted(pics + list(fixed.values()), key=lambda r: r["paragraph"])
            out["illustrations"] = pics
    else:
        if j["mode"] != engine.mode():
            raise RuntimeError("模型模式发生变化，请恢复原配置或新建任务")
        if stage == "review":
            out["audit"] = j["audit"] = media_review.inspect(j, FILES)
        online = j["mode"] == "在线模型"
        if online and stage in ("topic", "article") and j.get("tracking"):
            from . import editorial

            if j.get("pipeline") == "4.2" and stage == "topic":
                from . import desk42

                out.update(desk42.select(j, account, memories))
                pitch = out["pitches"][0]
                out.update(
                    brief=pitch,
                    topic=pitch["topic"],
                    pitch_index=0,
                    series_id=j["id"],
                    url=out["references"][pitch["refs"][0] - 1]["url"],
                )
            else:
                if j.get("pitches") and not j.get("research"):
                    from . import desk42

                    j["research"] = desk42.research(j["brief"], j["references"])
                task = editorial.plan if stage == "topic" else editorial.write
                out.update(task(j, account, memories))
            result = out[stage]
        elif stage == "review" and online:
            j["audit"].update(qa41.frames(j, FILES))
            rows, warnings = qa41.evidence(j)
            j["audit"]["evidence"] = rows
            j["audit"]["warnings"].extend(warnings)
            meter.trace("逐段核对来源", paragraphs=rows, warnings=warnings)
            if j.get("pipeline") == "4.2":
                if local_check_only(j):
                    j["audit"]["warnings"].extend(qa41.findings(j))
                    out.update(
                        review="当前版本仅复核文件与媒体指标，请对照初审意见人工确认。\n\n初审意见\n"
                        + j["review_log"][-1]["review"]
                        + "".join("\n本版核对 · " + w for w in j["audit"]["warnings"]),
                        needs_revision=False,
                    )
                else:
                    out.update(revision42.inspect(j))
                result = out["review"]
            else:
                result = qa41.review(j, account, memories)
        elif stage == "script" and j.get("script_override"):
            result = j["script_override"]
            j["direction"] = []
        elif stage == "script" and online:
            retry = j.pop("score_retry", "")
            package = None
            if retry:
                from . import film42

                prior = [
                    r["data"]["output"]
                    for r in read_trace(j["id"], retry)
                    if r["action"] == "模型返回" and r["data"].get("output")
                ]
                if prior:
                    try:
                        ids = {
                            broadcast._key(r)
                            for r in j["illustrations"]
                            if broadcast._usable(r)
                        }
                        score = film42.compile_score(
                            json.loads(prior[-1]), j["article"], ids, broadcast._parts
                        )
                        if film42.plausible_duration(score["script"]):
                            film42.match_assets(
                                score,
                                [
                                    dict(r, id=broadcast._key(r))
                                    for r in j["illustrations"]
                                    if broadcast._usable(r)
                                ],
                            )
                            package = score
                            meter.trace(
                                "恢复分镜",
                                result="上次模型返回已通过重新校验",
                                run=retry,
                            )
                    except (
                        ValueError,
                        TypeError,
                        KeyError,
                        OverflowError,
                        RecursionError,
                    ):
                        meter.trace("分镜校验退回", result="上次分镜仍不可用，重新生成")
            if not package:
                package = broadcast.direct(j, account, memories)
            result = package["script"]
            j["direction"] = package["direction"]
        else:
            result = engine.generate(stage, j, account, memories)
        if not isinstance(result, str) or not result.strip():
            raise ValueError("生成内容为空")
        out[stage] = result.strip()
        if stage == "review":
            audit = out["audit"]
            reused = audit["reused"]
            sound = "含音轨" if audit["audio"] else "无声预览"
            summary = f"稿件版本 {audit['version']} · 封面及 {audit['images']} 张配图 · {audit['shots']} 个分镜，其中 {reused} 个复用配图 · 视频解码通过（{sound}）"
            if audit["missing"]:
                summary += "\n待补图的段落 " + "、".join(map(str, audit["missing"]))
            out["review"] += "\n\n" + summary
        if stage == "edit":
            out["article"] = out.pop("edit")
        if stage == "script":
            out.update(scene_set(j, result, j.get("voice_mode", "system")))
        if stage == "distribution":
            out["clips"] = platforms(j, j["video"], j.get("audio"))
    with lock:
        j = job(key)
        j.update(out)
        record_output(out)
        if stage == "rewrite":
            meter.trace("局部返修", edits=out["patches"])
        if stage == "script":
            j.pop("score_retry", None)
            j.pop("previous_direction", None)
            j.pop("script_override", None)
        if stage == "review":
            j.pop("prior_review", None)
        if "article" in out:
            j.pop("refresh_research", None)
            if stage == "edit":
                j.pop("proof", None)
                j.pop("citations", None)
            j["history"].append(
                dict(
                    article=j["article"],
                    by=name,
                    time=datetime.now().isoformat(timespec="seconds"),
                )
            )
        j["active"].remove(name)
        j["agent"] = "、".join(j["active"])
        if name != "系统" and name not in j["done"]:
            j["done"].append(name)
        event(
            j,
            name,
            ("媒体校验" if name == "系统" else LABEL[stage]) + "完成",
            meter.snapshot(),
        )
        save(j)


LABEL = dict(
    coordinate="协调返修",
    rewrite="按审稿意见修订",
    trend="核对选题来源",
    topic="策划选题",
    article="撰写文章",
    poster="规划配图与制作封面",
    script="制作视频",
    reuse="复用配图重制分镜",
    review="审查内容",
    edit="修改稿件",
    distribution="生成平台版本",
    analysis="复盘数据",
)
PHASES = {
    "coordinate": ["coordinate"],
    "rewrite": ["rewrite"],
    "start": ["trend"],
    "topic": ["topic"],
    "article": ["article"],
    "edit": ["edit"],
    "production": ["poster"],
    "poster": ["poster", "reuse"],
    "reuse": ["reuse"],
    "script": ["script"],
    "review": ["review"],
    "distribution": ["distribution"],
    "analysis": ["analysis"],
}
NEXT = {
    "coordinate": "script",
    "rewrite": "production",
    "start": "topic",
    "topic": "待选题",
    "article": "production",
    "edit": "production",
    "production": "script",
    "poster": "review",
    "reuse": "review",
    "script": "review",
    "review": "待审核",
    "distribution": "待发布",
    "analysis": "已复盘",
}


class Flow(TypedDict):
    key: str
    phase: str


def run_phase(state):
    key, phase = state["key"], state["phase"]
    stages = PHASES[phase]
    # The clip must consume the committed images for this revision.
    for stage in stages:
        step(key, stage)
    with lock:
        j = job(key)
        dest = NEXT[phase]
        if phase == "review" and j.get("needs_revision"):
            dest = "coordinate"
            if "小改" in j["done"]:
                j["done"].remove("小改")
            event(j, "小审", "退回小改 · 第 %d 轮" % (j.get("rounds", 0) + 1))
        if phase == "coordinate":
            todo = j["revision_notes"]
            dest = (
                "rewrite"
                if "article" in todo
                else "production"
                if "poster" in todo
                else "script"
            )
            invalidate(j, ["review", "distribution"])
            if dest == "rewrite" and "小文" in j["done"]:
                j["done"].remove("小文")
            if "script" in todo:
                j["previous_direction"] = [
                    {
                        k: v
                        for k, v in shot.items()
                        if k not in {"chars", "start", "end", "coverage", "method"}
                    }
                    for shot in j.get("direction", [])
                ]
            event(
                j, "小改", "返修分派 · " + "、".join(revision42.OWNERS[k] for k in todo)
            )
        if phase == "rewrite":
            todo = j["revision_notes"]
            dest = (
                "production"
                if "poster" in todo or j.get("cover_changed")
                else "script"
                if "script" in todo
                else "review"
            )
            event(j, "小文", f"定点修改 {len(j.get('patches', []))} 处")
        if (
            phase == "production"
            and j.get("revision_notes")
            and "script" not in j["revision_notes"]
        ):
            usable = {
                broadcast._key(r) for r in j["illustrations"] if broadcast._usable(r)
            }
            if all(
                not d.get("asset") or d["asset"] in usable
                for d in j.get("direction", [])
            ):
                dest = "reuse"
        if phase == "review" and dest == "待审核":
            j.pop("cover_changed", None)
            j.pop("repair_pictures", None)
            j.pop("revision_notes", None)

        if j.get("tracking") and phase == "topic":
            dest = "article"
        if j.get("tracking") and phase == "article":
            dest = "待制作"
        if dest not in PHASES:
            j.update(status=dest, phase="", pause=False, agent="", active=[])
            event(
                j,
                "系统",
                {
                    "待选题": "等待确认选题",
                    "待制作": "热点报道已生成，等待制作图文视频",
                    "待审核": "等待人工审核",
                    "待发布": "平台草稿已就绪",
                    "已复盘": "复盘已保存",
                }[dest],
            )
        else:
            j["phase"] = dest
            if j["pause"]:
                j.update(status="已暂停", pause=False)
                event(j, "系统", "任务已暂停")
        save(j)
        return dict(phase=j["phase"] if j["status"] == RUN else "")


def route(s):
    return s["phase"] or END


builder = StateGraph(Flow)
for phase in PHASES:
    builder.add_node(phase, run_phase)
    builder.add_conditional_edges(phase, route)
builder.add_conditional_edges(START, route)
workflow = builder.compile()


def execute(key, phase):
    try:
        workflow.invoke(dict(key=key, phase=phase))
    except Exception as exc:
        with lock:
            j = job(key)
            text = meter.clean(str(exc))[:250]
            event(
                j,
                j["agent"] or "系统",
                "执行失败 · " + text,
                getattr(exc, "stage_metrics", None),
            )
            j.update(status="执行失败", active=[], agent="", error=text, pause=False)
            save(j)


def start(j, phase):
    j.update(phase=phase, status=RUN, agent="", active=[], pause=False, error="")
    save(j)
    pool.submit(execute, j["id"], phase)


def invalidate(j, stages):
    for stage in stages:
        if NAMES[stage] in j["done"]:
            j["done"].remove(NAMES[stage])
        if stage != "edit":
            j[stage] = ""
    if "review" in stages:
        j.pop("audit", None)
        j.pop("needs_revision", None)
    if "script" in stages:
        j.pop("score_retry", None)
        j.update(
            video="",
            audio="",
            animation="",
            storyboard=[],
            direction=[],
            video_cover="",
            social_cover="",
            wechat_cover="",
        )
    if "poster" in stages:
        j["illustrations"] = []
    j.update(clips={}, approved=None)


def clean(p, k, n=500):
    v = p.get(k, "")
    check(isinstance(v, str) and len(v) <= n, "字段格式或长度有误")
    return v.strip()


@meter.measured
def redo(key, mode, recording, old_status, revised=None):
    # Preserve the previous approved assets if a local render fails.
    try:
        with lock:
            j = job(key)
            begin_trace(j, mode)
            save(j)
        if mode == "art":
            result = {"illustrations": art.illustrate(j, FILES)}
        else:
            if revised:
                j["direction"] = revised
                j["script"] = "\n".join(row["text"] for row in revised)
            result = scene_set(j, j["script"], mode, recording)
            if revised:
                result.update(script=j["script"], prior_review=j["review"])
        with lock:
            j = job(key)
            invalidate(j, ["review", "distribution"])
            j.update(result, agent="", active=[])
            record_output(result)
            event(
                j,
                "小图" if mode == "art" else "小播",
                "配图已更新，重制分镜"
                if mode == "art"
                else "配音与视频已更新，检查媒体",
                meter.snapshot(),
            )
            if mode == "art" and "小播" in j["done"]:
                j["done"].remove("小播")
            start(j, "reuse" if mode == "art" else "review")
    except Exception as exc:
        with lock:
            j = job(key)
            msg = (
                meter.clean(str(exc))[:250]
                if isinstance(exc, ValueError)
                else type(exc).__name__
            )
            j.update(
                status=old_status,
                agent="",
                active=[],
                phase="",
                pause=False,
                error="素材生成失败，保留原版本 · " + msg[:140],
            )
            event(j, "小图" if mode == "art" else "小播", j["error"], meter.snapshot())
            save(j)


@app.post("/api/{action}")
def command(action: str, p: dict):
    if action == "lookup":
        q = clean(p, "query")
        check(q, "请输入关键词")
        try:
            return {"results": services.search(q, p.get("provider"))}
        except Exception:
            raise HTTPException(502, "搜索请求失败，请核对密钥和网络") from None
    if action == "refresh":
        if not refreshing.acquire(False):
            return {}
        try:
            trends, info = feed.refresh()
            if not trends:
                raise HTTPException(502, "刷新失败，已保留上次的信源")
            with lock:
                put("trends", trends)
                put("feed", info)
            return {}
        finally:
            refreshing.release()
    with lock:
        if action == "account":
            if "markdown" in p:
                old = get("account", DEFAULT)
                check(
                    p.get("guideVersion")
                    == profile.render(profile.source(old))["version"],
                    "规范已更新，请保留草稿后刷新页面",
                )
                md = clean(p, "markdown", 50000)
                check(md, "请填写账号规范")
                profile.render(md)
                put("account", profile.snapshot(dict(old, markdown=md)))
                return {}
            fields = {k: clean(p, k, 2000) for k in DEFAULT}
            check(fields["name"], "请输入账号名称")
            put("account", fields)
            return {}
        if action in ("memory", "forget"):
            text = clean(p, "text", 20000)
            check(text, "请输入记忆内容")
            memories = [x for x in get("memories", []) if x != text]
            put("memories", ([text] if action == "memory" else []) + memories)
            return {}
        tracking = None
        if action == "track":
            try:
                tracking = tracker.spec(p)
            except (TypeError, AttributeError, ValueError, KeyError) as exc:
                raise HTTPException(422, "请检查起止日期、信源或账号格式") from exc
            label = tracking["topic"] or "AI 产品、技术与功能"
            p = dict(
                title=f"{label} · {tracking['start']} 至 {tracking['end']}",
                source="AI News 追踪",
                voice_mode=p.get("voice_mode", ""),
            )
        original = None
        if action == "replay":
            original = job(clean(p, "id"))
            check(
                original.get("tracking")
                and original.get("references")
                and original["status"] != RUN,
                "请选择已有来源的追踪任务",
            )
            tracking = original["tracking"]
            p = {
                k: original.get(k, "")
                for k in ("title", "source", "url", "voice_mode", "summary")
            }
            p["evidence"] = original.get("evidence", [])
        if action in ("create", "track", "replay"):
            title = clean(p, "title")
            check(title, "请输入标题")
            check(
                sum(
                    json.loads(r[0])["status"] == RUN
                    for r in db.execute("select body from jobs")
                )
                < 3,
                "最多同时运行三项任务",
            )
            url = clean(p, "url", 2048)
            check(
                not url or url.startswith(("http://", "https://")),
                "来源需为 HTTP 或 HTTPS 链接",
            )
            voice = clean(p, "voice_mode") or (
                "ai"
                if services.settings()["cloudVoice"]
                else "system"
                if services.settings()["localVoice"]
                else "self"
            )
            check(voice in (*services.CLOUD_MODES, "system", "self"), "配音选项无效")
            check(
                voice not in services.CLOUD_MODES or services.settings()["cloudVoice"],
                "请配置云端语音",
            )
            provider = clean(p, "search_provider")
            check(
                not provider
                or provider == "deepseek"
                and services.settings()[provider],
                "尚未配置此搜索服务",
            )
            evidence = p.get("evidence", [])
            check(isinstance(evidence, list) and len(evidence) <= 8)
            for ref in evidence:
                check(
                    isinstance(ref, dict)
                    and clean(ref, "match", 90)
                    and clean(ref, "kind")
                    in ("GitHub", "X 原帖", "信源配图", "产品截图", "网页截图")
                )
                try:
                    art._parts(clean(ref, "url", 2048))
                except ValueError:
                    raise HTTPException(422, "请填写公开素材地址")
            previous = clean(p, "reuse_sources")
            j = dict(
                tracking=tracking,
                evidence=evidence,
                voice_mode=voice,
                search_provider=provider,
                references=job(previous).get("references", [])
                if previous
                else [
                    t
                    for t in get("trends", [])
                    if t.get("url") in (p.get("reference_urls") or [])
                ][:8],
                illustrations=[],
                id=uuid.uuid4().hex,
                title=title,
                summary=clean(p, "summary", 10000),
                source=clean(p, "source") or "手动录入",
                url=url,
                account=profile.snapshot(get("account", DEFAULT)),
                memories=get("memories", []),
                mode=engine.mode(),
                history=[],
                metrics=[],
                events=[],
                done=[],
                active=[],
                clips={},
                approved=None,
                topic="",
                article="",
                script="",
                review="",
                feedback="",
                poster="",
                video="",
                analysis="",
                distribution="",
            )
            j["pipeline"] = "4.2"
            if original:
                for field in (
                    "hits",
                    "coverage",
                    "references",
                    "trend",
                    "account",
                    "memories",
                ):
                    if field in original:
                        j[field] = original[field]
                j.update(baseline=original["id"], done=["小哨"])
                event(
                    j,
                    "小哨",
                    f"复用原期 {len(j.get('hits') or j['references'])} 条线索 · NewsAI",
                )
                start(j, "topic")
                return {"id": j["id"]}
            event(j, "编辑", "新建任务 · " + j["source"])
            start(j, "start")
            return {"id": j["id"]}
        if action in ("delete", "restore"):
            global revision
            key = clean(p, "id")
            src, dst = ("jobs", "trash") if action == "delete" else ("trash", "jobs")
            with db:
                row = db.execute(
                    f"select body from {src} where id=?", (key,)
                ).fetchone()
                check(row, "内容不存在")
                item = json.loads(row[0])
                check(item["status"] != RUN, "请等待任务完成或先暂停任务")
                check(item["version"] == p.get("version"))
                item["version"] += 1
                db.execute(
                    f"insert into {dst} values(?,?)",
                    (key, json.dumps(item, ensure_ascii=False)),
                )
                db.execute(f"delete from {src} where id=?", (key,))
            revision += 1
            return {}
        j = job(clean(p, "id"))
        if action in (
            "edit",
            "save",
            "poster",
            "script",
            "illustrate",
            "redub",
        ) and not j["account"].get("markdown"):
            current = get("account", DEFAULT)
            if current["name"] == j["account"]["name"]:
                j["account"] = profile.snapshot(current)
        status = j["status"]
        if action == "commission":
            index = p.get("index")
            check(
                type(index) is int and 0 <= index < len(j.get("pitches", [])),
                "选题不存在",
            )
            series = j["series_id"]
            for (entry,) in db.execute("select body from jobs"):
                item = json.loads(entry)
                if item.get("series_id") == series and item.get("pitch_index") == index:
                    return {"id": item["id"]}
            check(
                sum(
                    json.loads(r[0])["status"] == RUN
                    for r in db.execute("select body from jobs")
                )
                < 3,
                "最多同时运行三项任务",
            )
            check(engine.mode() == j["mode"], "模型模式有变化")
            child = {
                k: j[k]
                for k in (
                    "tracking",
                    "references",
                    "selection",
                    "pitches",
                    "series_id",
                    "coverage",
                    "hits",
                    "title",
                    "source",
                    "summary",
                    "account",
                    "mode",
                    "memories",
                    "pipeline",
                    "voice_mode",
                    "trend",
                )
                if k in j
            }
            pitch = j["pitches"][index]
            child.update(
                id=uuid.uuid4().hex,
                pitch_index=index,
                brief=pitch,
                topic=pitch["topic"],
                url=j["references"][pitch["refs"][0] - 1]["url"],
                events=[],
                metrics=[],
                done=["小哨", "小编"],
                evidence=[],
                illustrations=[],
                history=[],
                article="",
                script="",
                poster="",
                video="",
                review="",
                feedback="",
                analysis="",
                distribution="",
                approved=None,
                clips={},
            )
            event(child, "小编", f"同期开稿 · 选题 {index + 1}")
            start(child, "article")
            return {"id": child["id"]}
        if action == "pause":
            check(status == RUN and j.get("phase") != "media", "素材生成中，请稍候")
            j["pause"] = True
            event(j, "编辑", "请求在当前步骤结束后暂停")
            save(j)
            return {}
        check(status != RUN, "任务正在运行")
        if "version" in p:
            check(j["version"] == p["version"])
        if action in (
            "redub",
            "illustrate",
            "picture",
            "save",
            "edit",
            "poster",
            "script",
            "produce",
        ):
            j.setdefault("rounds", 0)
            j.pop("revision_notes", None)
        if action in ("redub", "illustrate", "picture"):
            check(status in ("待审核", "待发布"), "当前任务暂不支持编辑")
            if action == "picture":
                index = p.get("index")
                check(
                    type(index) is int and 0 <= index < len(j.get("illustrations", []))
                )
                try:
                    url = art.save_image(services.decode(p.get("data")), FILES)
                except Exception:
                    raise HTTPException(
                        422, "无法读取图片，请上传有效 JPG、PNG 或 WebP 文件"
                    ) from None
                j["illustrations"][index].update(
                    url=url,
                    kind="手动上传",
                    source="",
                    note="请确认使用权限",
                    reason="编辑替换",
                )
                event(j, "编辑", "手动替换配图，重制分镜并复审")
                invalidate(j, ["review", "distribution"])
                if "小播" in j["done"]:
                    j["done"].remove("小播")
                start(j, "reuse")
                return {}
            mode = "art" if action == "illustrate" else clean(p, "mode")
            check(mode in ("system", "self", *services.CLOUD_MODES, "art"))
            check(
                mode not in services.CLOUD_MODES or services.settings()["cloudVoice"],
                "尚未配置云端语音",
            )
            revised = None
            if p.get("shots") is not None:
                check(mode != "art")
                try:
                    revised = broadcast.revise(j.get("direction"), p["shots"])
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from None
            recording = ""
            if mode == "self":
                try:
                    recording = services.save_voice(
                        FILES, services.decode(p.get("data"))
                    )
                except ValueError as e:
                    raise HTTPException(422, str(e)) from None
            name = "小图" if mode == "art" else "小播"
            j.update(
                before_media=status,
                phase="media",
                status=RUN,
                agent=name,
                active=[name],
                error="",
            )
            event(j, name, "开始制作段落配图" if mode == "art" else "开始合成配音动画")
            save(j)
            pool.submit(redo, j["id"], mode, recording, status, revised)
            return {}
        if action == "report":
            check(status == "待制作" and j.get("tracking"))
            j["hits"] = [
                r
                for r in j["hits"]
                if not (
                    r["group"] == "机构官网"
                    and urlsplit(r["url"]).hostname.startswith(
                        ("community.", "forum.", "forums.")
                    )
                )
            ]
            for g, v in j["coverage"].items():
                v["count"] = sum(r["group"] == g for r in j["hits"])
            if not j.get("baseline") and not j.get("pitches"):
                j["references"] = tracker.select_sources(j["hits"])
            j["refresh_research"] = True
            check(j["references"], "没有可用信源")
            j["url"] = j["references"][0]["url"]
            if clean(p, "topic", 2000):
                j["topic"] = clean(p, "topic", 2000)
            event(j, "编辑", "从现有线索重新生成报道")
            start(j, "article")
        elif action == "produce":
            check(status == "待制作")
            event(j, "编辑", "确认报道，开始制作配图与视频")
            start(j, "production")
        elif action == "recheck":
            check(False, "每次制作只审改一轮，请人工确认剩余意见")
        elif action == "resume":
            check(status in ("已暂停", "执行失败"))
            # Migrate pre-split jobs that checkpointed the poster before a failed video.
            if (
                j["phase"] == "production"
                and j.get("poster")
                and j["events"][0]["agent"] == "小播"
            ):
                j["phase"] = "script"
            if (
                status == "执行失败"
                and j["phase"] == "script"
                and "分镜无法安全渲染" in j.get("error", "")
            ):
                j["score_retry"] = next(
                    (
                        e["trace"]
                        for e in j["events"]
                        if e.get("trace") and e["agent"] == "小播"
                    ),
                    "",
                )
            event(j, "编辑", "恢复执行")
            start(j, j["phase"])
        elif action == "confirm":
            check(status == "待选题")
            j["topic"] = clean(p, "topic", 2000) or j["topic"]
            if clean(p, "script", 2000):
                j["script_override"] = clean(p, "script", 2000)
                event(j, "编辑", "指定本期口播稿")
            event(j, "编辑", "确认选题")
            start(j, "article")
        elif action in ("save", "edit", "poster", "script"):
            check(status in ("待审核", "待发布"), "请在审核或待发布阶段修改")
            phases = ["review", "distribution"]
            if action in ("save", "edit"):
                phases += ["poster", "script"]
            else:
                phases += [action]
            if action == "save":
                content = clean(p, "article", 80000)
                check(content, "正文不能为空")
                j["topic"] = clean(p, "topic", 2000) or j["topic"]
                j["script_override"] = clean(p, "script", 2000)
                if j["script_override"]:
                    event(j, "编辑", "采用校订口播稿，重新渲染视频")
                import re

                j["citations"] = sorted(
                    set(map(int, re.findall(r"\[(\d+)\]", content)))
                )
                j["proof"] = [
                    item for item in j.get("proof", []) if item["ref"] in j["citations"]
                ]
                j["prior_review"] = j["review"]
                j["article"] = content
                j["history"].append(
                    dict(
                        article=content,
                        by="编辑",
                        time=datetime.now().isoformat(timespec="seconds"),
                    )
                )
            if action == "edit":
                j["prior_review"] = j["review"]
                j["feedback"] = clean(p, "feedback", 3000)
                check(j["feedback"], "请填写修改意见")
                if engine.mode() == "本地模板":
                    try:
                        engine.generate("edit", j, j["account"], j["memories"])
                    except ValueError as exc:
                        raise HTTPException(422, str(exc)) from exc
                event(j, "编辑", "退回修改 · " + j["feedback"])
            else:
                event(
                    j,
                    "编辑",
                    {"save": "保存新版本", "poster": "重制图片", "script": "重制视频"}[
                        action
                    ],
                )
            if action == "edit" and "小改" in j["done"]:
                j["done"].remove("小改")
            if action == "poster" and "小播" in j["done"]:
                j["done"].remove("小播")
            dest = "production" if action == "save" else action
            if j.get("pipeline") == "4.2" and j["mode"] == "在线模型":
                if action == "edit":
                    j.update(revision_notes={"article": j["feedback"]}, issues=[])
                    phases, dest = ["review", "distribution"], "rewrite"
                elif action == "save" and not j.get("script_override"):
                    old = job(j["id"])
                    if old["topic"] == j["topic"] and len(
                        old["article"].splitlines()
                    ) == len(content.splitlines()):
                        phases, dest = ["review", "distribution"], "review"
            invalidate(j, phases)
            start(j, dest)
        elif action == "approve":
            check(
                status == "待审核"
                and all(j[k] for k in ("review", "article", "poster", "video"))
            )
            check(
                j.get("voice_mode") != "self" or j.get("audio"),
                "请先在视频生产页上传自己的录音或选择合成配音",
            )
            j["approved"] = len(j["history"])
            event(j, "编辑", "人工确认第 %d 版，开始生成平台草稿" % j["approved"])
            start(j, "distribution")
        elif action == "publish":
            check(status == "待发布")
            j.update(
                status="已发布", published=datetime.now().isoformat(timespec="seconds")
            )
            event(j, "编辑", "人工确认已在外部发布")
            save(j)
        elif action == "metric":
            check(status in ("已发布", "已复盘"), "请先在平台视频页确认已在外部发布")
            try:
                row = {k: int(p[k]) for k in ("views", "likes", "saves")}
                day = date.fromisoformat(p["date"])
                if min(row.values()) < 0 or day > date.today():
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                raise HTTPException(422, "请核对日期和非负整数指标")
            row.update(platform=clean(p, "platform"), date=day.isoformat())
            check(row["platform"] in PLATFORMS + ["公众号"], "平台无效")
            j["metrics"] = [
                m
                for m in j["metrics"]
                if (m["date"], m["platform"]) != (row["date"], row["platform"])
            ] + [row]
            j.update(status="已发布", analysis="")
            if "小数" in j["done"]:
                j["done"].remove("小数")
            event(j, "编辑", "录入数据 · " + row["platform"])
            save(j)
        elif action == "analyze":
            check(j["metrics"], "请先录入发布数据")
            start(j, "analysis")
        else:
            raise HTTPException(404)
        return {}


app.mount("/media", StaticFiles(directory=FILES), name="media")
app.mount(
    "/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="ui"
)
