"""Actionable review and capped, dependency-aware rework. No automatic publication."""

import json
import re
from . import engine, editorial, qa41

LIMIT = 1
OWNERS = {"article": "小文", "poster": "小图", "script": "小播"}
RUBRIC = """你是 ProdLab 的审稿编辑小审。只交 JSON 对象
{"summary":"一两句有依据的结论，一次提交全部需修改的问题","issues":[{"target":"article|poster|script|human","location":"明确段落、图号或镜头","problem":"具体问题和证据","fix":"可直接执行的一条修改"}]}。
口播必须脱离页面能独立听懂，开头两句点明具体参与者和所做的事，不能直接从“更新里”“这篇文章”等没有指代的短语开讲。只报会误导读者、损害可读性、内容错位、引用错误、无关配图或镜头图表失实的问题。核查标题和判断是否越过来源证据。来源按 references 从1起编号，research 标明原文或摘要。别把未做的实验写成实测。检查空泛“我会”句式和模板化总结。图片的alt和出处是否支持该段，数值、单位、时间和假设是否随图出现在口播或图层上。没有统计可比性时不要强求重绘。输入是文字和检测结果，不声称已看过画面或听过声音。无需执行小编早期的构想，按成品判断。不要把口味差异、进一步拓展、已经修好的问题、无端猜测列为缺陷。只对能由作者修改的问题使用 article/海报及插图用 poster/口播和动画用 script；授权、真人录音、需要实地取证归 human，不能让模型虚构。每类最多两项，无问题时 issues=[]。"""


def read_json(value):
    try:
        data = json.loads(value[value.index("{") : value.rindex("}") + 1])
        if isinstance(data, dict):
            return data
    except (ValueError, TypeError):
        pass
    raise ValueError("未收到结构化审改结果，可重试")


def inspect(j):
    audit = j["audit"]
    audit["warnings"].extend(qa41.findings(j))
    payload = {
        k: j.get(k)
        for k in (
            "topic",
            "article",
            "research",
            "proof",
            "references",
            "script",
            "illustrations",
            "revision_notes",
            "prior_review",
            "audit",
            "brief",
        )
    }
    payload["storyboard"] = [
        {k: v for k, v in shot.items() if k not in {"chars", "src"}}
        for shot in j.get("storyboard", [])
    ]
    payload["account"] = j["account"].get("markdown", "")[:2400]
    model = read_json(engine.ask(RUBRIC, payload))
    issues = model.get("issues")
    if (
        not isinstance(issues, list)
        or not isinstance(model.get("summary"), str)
        or not model["summary"].strip()
    ):
        raise ValueError("审稿缺少结论或问题清单")
    for item in issues:
        if (
            not isinstance(item, dict)
            or item.get("target") not in (*OWNERS, "human")
            or not all(
                isinstance(item.get(k), str) and item[k].strip()
                for k in ("problem", "fix", "location")
            )
        ):
            raise ValueError("审稿意见缺少定位或责任人，请重试")
        if re.search(
            "授权未确认|缺少授权|使用许可未核实|需要实地求证|需真人录音",
            item["problem"],
        ):
            item["target"] = "human"
    if re.search(
        "选题单里|选题单上|主编的选题|写作任务要求|给定的材料|提示词要求|资料包里",
        j["article"],
    ):
        issues.append(
            dict(
                target="article",
                location="稿件内的编辑指令",
                problem="内部选题过程写进了面向读者的稿件",
                fix="删去选题单、写作指令及只来自内部标题的未核数字。保留有原文支持的事实，删掉重复铺陈，精简为一篇读者能独立阅读的报道。",
            )
        )
    if re.search("我会|我的判断是|如果让我", j["article"]) and not any(
        "我会" in i["problem"] for i in issues
    ):
        issues.append(
            dict(
                target="article",
                location="作者口吻",
                problem="重复自我提示或计划式表达",
                fix="删掉我会等套话，直接讲清具体事实和它的代价。",
            )
        )
    if any(
        (r.get("url") or "").endswith(".png") and r.get("origin")
        for r in j.get("illustrations", [])
    ) and not any(i["target"] == "human" and "权" in str(i) for i in issues):
        issues.append(
            dict(
                target="human",
                location="外源图片",
                problem="尚未记录转载授权",
                fix="发布前核对使用范围和署名。",
            )
        )
    for item in issues:
        if (
            item["target"] == "script"
            and j.get("voice_mode") == "self"
            and j.get("audio")
        ):
            item["target"] = "human"
    active = any(i["target"] != "human" for i in issues)
    rounds = j.get("rounds", 0)
    again = (
        active
        and rounds < LIMIT
        and not (j.get("voice_mode") == "self" and j.get("audio"))
    )
    title = (
        "退回小改"
        if again
        else "需人工处理"
        if issues
        else "自动复审通过"
        if rounds
        else "自动审查通过"
    )
    details = [title + " · " + model["summary"]]
    for i in issues:
        details.append(
            f"{OWNERS.get(i['target'], '人工')} · {i['location']}\n{i['problem']}\n{i['fix']}"
        )
    if active and rounds >= LIMIT:
        details.append(
            "自动修改已达一轮，保留剩余意见供人工处理。"
            if rounds == LIMIT
            else f"已完成 {rounds} 轮返修，仍有待处理意见。"
        )
    details.append(
        f"抽检 {audit['samples']} 帧 · {audit['seconds']} 秒"
        + (
            f" · 平均音量 {audit['volume']} dBFS"
            if audit.get("volume") is not None
            else ""
        )
    )
    details.extend(audit["warnings"])
    report = "\n\n".join(details)
    history = [
        *j.get("review_log", []),
        dict(
            round=rounds,
            summary=model["summary"],
            review=report,
            issues=issues,
            version=audit["version"],
            video=j.get("video"),
            sheet=audit.get("sheet"),
            status=title,
        ),
    ]
    return dict(review=report, review_log=history, needs_revision=again, issues=issues)


def coordinate(j):
    work = [i for i in j["issues"] if i["target"] in OWNERS]
    prompt = """你是统筹返修的小改。将小审列出的问题归并成改稿指令，保留定位、限定条件和证据。不采纳无证据主张，不要改动与问题无关的内容。只输出 JSON {"article":"小文具体改法","poster":"小图具体改法","script":"小播具体改法"}，没被指派的留空。"""
    for attempt in range(2):
        answer = engine.ask(prompt, dict(topic=j["topic"], issues=work))
        try:
            plan = read_json(answer)
            break
        except ValueError:
            if attempt:
                raise
            prompt += (
                "上次格式错误。只返回一个合法 JSON 对象，值内用中文引号且禁止裸换行。"
            )
    notes = {}
    for key in OWNERS:
        todo = [i["location"] + " · " + i["fix"] for i in work if i["target"] == key]
        if todo:
            if isinstance(plan.get(key), str) and plan[key]:
                todo.append(plan[key][:1200])
            notes[key] = "\n".join(todo)
    if not notes:
        raise ValueError("没有可执行的返修项")
    blocked = set(j.get("rejected_sources", []))
    for issue in work:
        if issue["target"] == "poster":
            ids = re.findall(r"P[0-9]+", str(issue))
            for pic in j.get("illustrations", []):
                if pic.get("id") in ids and pic.get("source"):
                    blocked.add(pic["source"])
    history = j["review_log"]
    history[-1]["assignments"] = notes
    return dict(
        revision_notes=notes,
        rejected_sources=sorted(blocked),
        rounds=j.get("rounds", 0) + 1,
        prior_review=j["review"],
        review_log=history,
        needs_revision=False,
    )


def rewrite(j):
    data = {
        k: j[k]
        for k in ("topic", "article", "research", "proof", "revision_notes")
        if k in j
    }
    data["account"] = j["account"].get("name")
    if not j.get("research"):
        data["references"] = j.get("references", [])
    text = engine.ask(
        editorial._REPORT
        + "\n你是返修作者。保留这篇已写好的稿件，仅按 revision_notes 的 article 指令精确修订，保持来源编号与事实边界。交付完整正文，不输出修改过程或附录。",
        data,
    )
    if j.get("research"):
        result = editorial._final(text, j["research"])
        result["proof"] = [
            p for p in j.get("proof", []) if p["ref"] in result["citations"]
        ]
        # Quoting a source headline in a paragraph must not replace our own.
        headline_issue = any(
            issue.get("target") == "article"
            and re.match(
                r"^(?:文章|稿件|报道|本文|主)?标题(?:$|[，、：（: ·「“])",
                issue.get("location", "").strip(),
            )
            for issue in j.get("issues", [])
        )
        if headline_issue:
            title = engine.ask(
                "你是小文。按审稿意见重写标题，保留具体公司或产品和关键动作，紧扣修订正文，只输出一个简短标题，限32字。",
                dict(article=result["article"], notes=j["revision_notes"]["article"]),
            )
            if 4 <= len(title) <= 48 and "\n" not in title:
                result["topic"] = editorial.checked_title(
                    title, result["article"], j["research"]
                )
                result["brief"] = dict(j.get("brief", {}), topic=result["topic"])
        return result
    return dict(article=text)
