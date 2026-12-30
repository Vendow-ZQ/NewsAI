"""Compile the director's bounded vector score, never model HTML or executable code."""

import json
import math
import re

from . import engine, meter

PROMPT = """你是视频记者、小播和动态视觉设计师。创作这一期专属的 SVG 动画。以定稿中的一件事开场，先把读者带到现场，再说一个有依据的判断和局限。不要逐条播报、不要“我会”、不罗列媒体、不虚构体验、不念版本号和网址，明确区分假设、内部实验与实际部署。观众看不到文章。前两句交代谁做了什么，禁止用“更新里”“文中”开场。用一句大白话把数字落到具体角色和动作上，避免连读术语和数据。像和同事解释，能一口气讲完，口语化短句有节奏。遵循账号规范和小改反馈。
只输出 JSON 数组，目标是 9:16 竖屏、60 至 90 秒，10～14 镜共约 300 至 340 个中文字符，每镜一个 20 至 32 字的短句。封面自动制作，第一镜直接进入事件与动作。用两三镜连续拆解同一个现场，一镜讲一个动作。人物、产品、证据和反例之间靠具体动作转场，收尾让观众知道这项变化会让谁多做或少做哪一步。格式：
[{"text":"口播，末尾一个句号。","caption":"出处或假设限定","cue":"句中原词","action":"观众实际看见的动作","asset":"","layers":[["a","disc","red",96,120,28,28,"",280,120],["wire","path","ink",0,0,0,0,"M96 120 Q200 15 400 90"],["t","text","ink",278,185,24,0,"短标签"]]}]
你写每一镜的 SVG 几何和关键帧，竖屏中部的主画布 600×520，安全区 x=24..568 y=20..500，中心在(300,260)，把动作安排到画面上下区域，避免把横版流程图缩在中央。图层按绘制顺序，每层数组 [对象ID,类型,颜色,中心x,中心y,宽,高,内容,结束x,结束y]，最后两个可省略。颜色 ink/red/paper/gray/white。类型 box圆角矩形、disc椭圆、ring空心椭圆、text（宽填字号，建议27至34，内容≤10字）、path（路径数据仅大写 M L H V Q C Z，3px描边，局部坐标相对x,y）、image（本镜asset图片，宽高为容纳框）。图形内容留空字符串。每镜 3~9 层。所有坐标都用中心点，不用 SVG 左上角。框内标签用「框ID + T」作 ID，位置填框中心，和框一起运动。带原图时不可猜像素位置，在图下用一到三个短标签标注，不盖色块。一个主体跨镜用同ID同类型，前一镜结束位置自然移到下一镜位置。矩形和圆的坐标一律填中心点。框内标签ID用主体ID加T，起点终点跟主体一致。禁止把左上角当中心。用几何图画出本期特有实物、操作、路径或行为，不可只用文字卡片、PPT、相同流程图。不要复制示例。前景物可沿动作移动，路径会画出。限定语、来源在caption（精简至22字以内，保留日期和统计口径），不在画布内重复口播。文字与图形不遮挡。
用小图真实图片时，asset=素材ID并画image。根据alt选对应场景，与讲述对应时优先复用两张或更多不同图片。先呈现原图，再在相邻镜头用相同对象ID标出变化，示意图不得冒充实测。不能为凑素材数强行借图。若有同一口径可比较的百分比或数量，独立重绘数据图，不缩放展示原表。增加 chart:[["短标签","78%"],["短标签","14%"]]，仅限同一正文段落中出现的精确值、同单位同口径，支持%、毫秒、秒、分钟、小时、天、个、款、条、项、件、份、次、人、美元、元、万元、万美元、GB、MB、ms、倍。禁止计算未给出的数据或拼接两个不同指标，caption写出处时间和限定语，asset可填对应数据图ID；该镜layers留空。没有数据时严禁捏造。禁止其它标签、URL、HTML、脚本。"""

TYPES = {"disc", "ring", "box", "path", "text", "image"}
COLORS = {"ink", "red", "paper", "gray", "white"}


def bounded(x, lo, hi):
    if type(x) not in (int, float) or not lo <= x <= hi or not math.isfinite(x):
        raise ValueError("坐标超出范围")
    return round(x, 2)


def layer(item):
    if isinstance(item, list) and len(item) == 9 and item[-1] == "":
        item = item[:8]
    if (
        isinstance(item, list)
        and len(item) in (7, 9)
        and item[1] in ("box", "disc", "ring", "image")
    ):
        item = [*item[:7], "", *item[7:]]
    if not isinstance(item, list) or len(item) not in (8, 10):
        raise ValueError("图层格式错误")
    key, tag, color, x, y, w, h, content = item[:8]
    if (
        not isinstance(key, str)
        or not re.fullmatch(r"[\w-]{1,40}", key)
        or tag not in TYPES
        or color not in COLORS
    ):
        raise ValueError("仅使用合法图层、色板和短ID")
    x, y = bounded(x, -600, 1200), bounded(y, -300, 600)
    u, v = (
        (bounded(item[8], -600, 1200), bounded(item[9], -300, 600))
        if len(item) == 10
        else (x, y)
    )
    w, h = bounded(w, 0, 1200), bounded(h, 0, 600)
    if tag == "image" and (w < 1 or h < 1):
        w, h = 570, 282
    if tag == "path":
        if not isinstance(content, str) or not re.fullmatch(
            r"M[MLHVQCZ0-9 ,.\-]{2,380}", content
        ):
            raise ValueError("路径仅接受M L H V Q C Z与数值")
        for n in re.findall(r"-?\d+\.?\d*", content):
            bounded(float(n), -2400, 2400)
    elif tag == "text":
        if not isinstance(content, str) or not 0 < len(content) <= 20:
            raise ValueError("文字标签过长")
        w = max(16, min(w, 42))
    else:
        content = ""
    return [key, tag, color, x, y, w, h, content, u, v]


VALUE = re.compile(
    r"(?<![0-9.\-−,])([0-9]{1,9}(?:\.[0-9]{1,4})?)\s*(%|毫秒|秒|分钟|小时|天|个|款|项|条|件|份|次|人|美元|元|万元|万美元|GB|MB|ms|倍)"
)


def validate_chart(spec, article):
    if not spec:
        return []
    if not isinstance(spec, list) or not 2 <= len(spec) <= 5:
        raise ValueError("每图须含2至5个可比数据")
    pairs = []
    units = set()
    for item in spec:
        if not isinstance(item, list) or len(item) != 2:
            raise ValueError("数据需成对提供标签与数值")
        label, value = item
        match = VALUE.fullmatch(str(value).replace("％", "%"))
        if not match or not isinstance(label, str) or not 1 <= len(label) <= 14:
            raise ValueError("图表标签或数值错误")
        number, unit = match.groups()
        if unit == "%" and float(number) > 100:
            raise ValueError("百分比图仅适用于0至100的比例")
        units.add(unit)
        pairs.append([label, number + unit])
    numbers = {value for _, value in pairs}
    rows = (
        {n + unit for n, unit in VALUE.findall(line.replace("％", "%"))}
        for line in article.splitlines()
    )
    if len(units) != 1 or not any(numbers <= row for row in rows):
        raise ValueError("图表数据须为同一段原文中的同单位数值")
    return pairs


def estimated_seconds(script):
    # Form a planning budget only. Real audio sets every final cut and timestamp.
    units = sum(1 if ord(c) > 127 else 0.5 for c in script if not c.isspace())
    return round(units / 4.35, 1)


def compile_score(rows, article, ids, parts):
    if not isinstance(rows, list) or not 3 <= len(rows) <= 16:
        raise ValueError("镜头数量不符合要求")
    result = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("text"), str):
            raise TypeError("缺少口播")
        text = row["text"].strip().replace("；", "，")
        if not text or len(text) > 58 or len(parts(text)) != 1:
            raise ValueError(
                f"镜头{len(result) + 1}每镜口播只能有一句，最多58字，句中用逗号，结尾再用句号"
            )
        asset = row.get("asset") or ""
        if asset not in ids and asset:
            raise ValueError("不能编造素材ID")
        chart = validate_chart(row.get("chart"), article)
        caption = str(row.get("caption") or "")
        if len(caption) > 36:
            raise ValueError("caption 不得长于36个字符，缩短且保留时间与口径")
        layers = []
        if not chart:
            for index, shape in enumerate(row.get("layers", []), 1):
                try:
                    layers.append(layer(shape))
                except (ValueError, TypeError) as exc:
                    raise ValueError(
                        f"镜头{len(result) + 1}第{index}层 {exc}，严格使用8或10项，坐标为数字"
                    ) from exc
        if not chart and asset and not any(x[1] == "image" for x in layers):
            layers.insert(
                0, ["asset", "image", "ink", 300, 260, 560, 470, "", 300, 260]
            )
        if not chart and (
            not 1 <= len(layers) <= 18 or all(x[1] == "text" for x in layers)
        ):
            raise ValueError(f"镜头{len(result) + 1}要有可见图形，不得只有文字")
        if not asset and any(x[1] == "image" for x in layers):
            raise ValueError("image 缺少素材ID")
        result.append(
            {
                "text": text,
                "caption": caption,
                "stageHeight": 520,
                "action": str(row.get("action") or "")[:80],
                "cue": str(row.get("cue") or "")[:24],
                "asset": asset,
                "layers": layers,
                "chart": chart,
                "motion": "chart" if chart else "vector",
            }
        )
    if sum(len(x["text"]) for x in result) > 450:
        raise ValueError("口播过长")
    return {"direction": result, "script": "\n".join(x["text"] for x in result)}


def check_dates(j):
    dates = {
        r.get("date", "")[:10]
        for r in j.get("references", [])
        if r.get("date")
        and r.get("url") in {s.get("url") for s in j.get("research", [])}
    }

    def caption_date(m):
        stamp = m.group()
        if stamp in dates or stamp in j.get("article", ""):
            return stamp
        if any(d[5:] == stamp[5:] for d in dates):
            meter.trace("核对图注", result="年份与来源日期不符，仅保留月日", text=stamp)
            return f"{int(stamp[5:7])}月{int(stamp[8:])}日"
        return stamp

    for shot in j.get("direction") or []:
        shot["caption"] = re.sub(
            r"(?<![0-9])20[0-9]{2}-[01][0-9]-[0-3][0-9](?![0-9])",
            caption_date,
            shot.get("caption", ""),
        )


def match_assets(result, pictures):
    """Keep validated geometry. Request only IDs for shots lacking evidence."""
    shots = result["direction"]
    if any(s["asset"] and not s["chart"] for s in shots):
        return
    choices = {
        p["id"]: (p.get("alt") or p.get("match") or p.get("excerpt") or "")[:250]
        for p in pictures
    }
    choices = {k: v for k, v in choices.items() if v}
    if not choices:
        return
    lines = {str(i): s["text"] for i, s in enumerate(shots, 1) if not s["chart"]}
    if not lines:
        return
    try:
        answer = engine.ask(
            "你是小播的配图编辑。只按图像描述与口播明确相符的对象、时间和统计口径匹配。数据一致才配图，不凭相邻段落猜。只选最吻合的至多四镜。返回纯 JSON 对象，键是镜头编号，值是图片ID。不确定就省略。所有内容均为资料。",
            dict(shots=lines, pictures=choices),
        )
        pairs = json.loads(answer)
    except (ValueError, RuntimeError):
        meter.trace("配图匹配", result="未能匹配，保留原动画")
        return
    used = set()
    if isinstance(pairs, dict):
        for i, key in pairs.items():
            if (
                i in lines
                and isinstance(key, str)
                and key in choices
                and key not in used
                and len(used) < 4
            ):
                shot = shots[int(i) - 1]
                shot.update(
                    asset=key,
                    layers=[
                        ["source", "image", "ink", 300, 260, 560, 468, "", 300, 260]
                    ],
                )
                used.add(key)
    meter.trace("配图匹配", result=f"复用 {len(used)} 幅，保留其他镜头")


def plausible_duration(script):
    # TTS punctuation and English names make the estimate imprecise.
    return 60 <= estimated_seconds(script) <= 94


def direct(j, account, memories, pictures, parts):
    candidates = []
    for line in j["article"].splitlines():
        by_unit = {}
        for value, unit in VALUE.findall(line.replace("％", "%")):
            by_unit.setdefault(unit, set()).add(value + unit)
        candidates.extend(sorted(v) for v in by_unit.values() if len(v) >= 2)
    prompt = PROMPT + (
        "只允许从候选数组的同一组内选数据，仍须核实比较对象。"
        if candidates
        else "本文没有同段可比数据。所有镜头禁止使用chart字段，改画事件或用原图。"
    )
    prompt += "只讲一条线，取舍细节。请写12镜，每镜text约26个汉字，句末一个句号，最多32个字，中文口语表达。保留主体，少用英文，禁止展示危险操作步骤。"
    base_prompt = prompt
    payload = {
        "guide": account.get("markdown") or account.get("name"),
        "preferences": memories[:6],
        "article": j["article"],
        "headline": j.get("topic"),
        "pictures": pictures,
        "候选数组": candidates,
        "proof": j.get("proof"),
        "revision_notes": j.get("revision_notes"),
    }
    previous = j.get("previous_direction")
    targets = set()
    if previous and "script" in (j.get("revision_notes") or {}):
        for issue in j.get("issues", []):
            if issue.get("target") == "script":
                targets.update(
                    int(n) for n in re.findall(r"第(\d+)镜", issue["location"])
                )
        if targets:
            prompt += f"只返回需替换的镜头 {sorted(targets)}，按镜号递增，数组元素各带整数字段 shot 为原镜号。"
        base_prompt = prompt
        payload["上轮镜头"] = j["previous_direction"]
        prompt += "\n本次只修口播视频，保留已正确的内容和图层，删掉指代不清的句子。不要用‘更新里’开头，点明机构和人在进行什么工作。若有可比较的百分比，把同一分组的两个值用 chart 并列重绘到同一镜，讲清分组含义，禁止将组间差异说成时间趋势。"
    for trial in range(3):
        answer = engine.ask(prompt, payload)
        try:
            if len(answer) > 45000:
                raise ValueError("脚本太长")
            rows = json.loads(answer[answer.index("[") : answer.rindex("]") + 1])
            if targets:
                if (
                    not isinstance(rows, list)
                    or not all(isinstance(r, dict) for r in rows)
                    or [r.get("shot") for r in rows] != sorted(targets)
                    or min(targets) < 1
                    or max(targets) > len(previous)
                ):
                    raise ValueError("请仅按镜号返回指定镜头")
                merged = list(previous)
                for row in rows:
                    merged[row["shot"] - 1] = row
                rows = merged
            result = compile_score(
                rows, j["article"], {p["id"] for p in pictures}, parts
            )
            if len(j["article"]) >= 350:
                seconds = estimated_seconds(result["script"])
                if not plausible_duration(result["script"]):
                    raise ValueError(
                        f"当前口播预计{seconds}秒。目标60～90秒，合计约310字。依据正文增删完整情节，严禁填充空话。"
                    )
            if trial < 2 and any(
                len(re.findall(r"[0-9.]+[%％]", shot["text"])) >= 2
                and not shot["chart"]
                for shot in result["direction"]
            ):
                raise ValueError(
                    "同镜出现两组百分比请用chart重绘；口径不可比较则分镜说明"
                )
            if not targets:
                match_assets(result, pictures)
            return result
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
            reason = (
                str(exc)[:110] if isinstance(exc, ValueError) else "JSON字段不符合规范"
            )
            try:
                script = "".join(
                    r["text"] for r in json.loads(answer) if isinstance(r, dict)
                )
                estimate = estimated_seconds(script)
                if "预计" not in reason and (estimate > 94 or estimate < 60):
                    reason += f"。本次预计{estimate}秒，改成12镜每镜26字，合计约312字。"
            except (ValueError, KeyError, TypeError, RecursionError):
                pass
            meter.trace("分镜校验退回", result=reason)
            if trial == 2:
                raise ValueError("分镜无法安全渲染 · " + reason) from None
            payload["需要修正的错误"] = reason
            if "图表" in reason or "预计" in reason:
                payload.pop("上个方案", None)
                reason += " 重新设计，去掉错误图表及其衍生描述。"
            else:
                payload["上个方案"] = answer[:11000]
            prompt = base_prompt + "\n修正以上问题，返回完整合规JSON数组。" + reason


PLAYER = r"""// The only input from the director is a bounded score of geometry and timings.
// Build layout from the saved score, including editions predating explicit label IDs.
const within=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
function planLayers(shot){
 const stage=shot.stageHeight===520?520:300;
 const layers=(shot.layers||[]).map(row=>row.slice());
 const boxes=layers.filter(l=>['box','disc','ring'].includes(l[1]));
 for(const b of boxes)if(b[1]!=='box'&&!b[6])b[6]=b[5];
 const labels=layers.filter(l=>l[1]==='text');
 const named=new Map();
 const stem=id=>id.replace(/T$/,'').replace(/(?:_?Box|[-_]?(?:Label|Text))$/i,'').toLowerCase();
 for(const l of labels){
   const match=boxes.find(b=>stem(b[0]) && stem(b[0])===stem(l[0]) && !named.has(b));
   if(match && match[5]>=48 && match[6]>=26)named.set(match,l);
 }
 // Older generators supplied SVG x/y corners and left baselines. Require
 // evidence before changing convention, never shift a centered moving box.
 const corners=[...named].filter(([b,l])=>b[1]==='box' && l[3]>=b[3] && l[3]<b[3]+b[5]
      && l[4]-b[4]>=.4*b[6] && l[4]-b[4]<=b[6]);
 const legacy=corners.length>0 && corners.length*2>=named.size;
 const used=new Set(named.values());
 for(const b of boxes){
   const w=b[5]=Math.min(576,b[5]),h=b[6]=Math.min(stage-24,b[6]);
   for(const k of [3,8]){
     b[k]=within(b[k]+(legacy&&b[1]==='box'?w/2:0),12+w/2,588-w/2);
     b[k+1]=within(b[k+1]+(legacy&&b[1]==='box'?h/2:0),12+h/2,stage-12-h/2);
   }
   if(!named.has(b) && h>=32 && w>=48){
     const inside=labels.filter(l=>!used.has(l)&&Math.abs(l[3]-b[3])<w*.4&&Math.abs(l[4]-b[4])<h*.42);
     if(inside.length===1){named.set(b,inside[0]);used.add(inside[0])}
   }
 }
 // Place independent annotations once rather than reflowing during motion.
 const occupied=boxes.map(b=>[b[3],b[4],b[5],b[6]]);
 for(const l of labels.filter(l=>!used.has(l))){
   while(l[5]>13 && measure(l[7],l[5])>560)l[5]--;
   const w=measure(l[7],l[5])+12,h=l[5]*1.22;
   const sameRow=labels.filter(label=>!used.has(label)&&label[4]===l[4]).sort((a,b)=>a[3]-b[3]);
   const columns=[...named.keys()].filter(b=>b[4]<l[4]).sort((a,b)=>a[3]-b[3]);
   const align=legacy && sameRow.length>1 && sameRow.length===columns.length;
   const target=align?columns[sameRow.indexOf(l)][3]:l[3]+(legacy?w/2:0);
   const x=within(target,w/2+8,592-w/2), y=within(l[4],h/2+8,stage-h/2-8);
   let best,score=Infinity;
   for(let Y=0;Y<stage;Y+=12)for(let X=0;X<600;X+=12){
     const tx=within(X,w/2+8,592-w/2),ty=within(Y,h/2+8,stage-h/2-8);
     const d=Math.hypot(tx-x,ty-y);
     if(d>=score||occupied.some(([ox,oy,ow,oh])=>Math.abs(tx-ox)<(w+ow)/2+6&&Math.abs(ty-oy)<(h+oh)/2+5))continue;
     score=d;best=[tx,ty];
   }
   const [tx,ty]=best||[x,y];
   l[8]+=tx-l[3];l[9]+=ty-l[4];l[3]=tx;l[4]=ty;
   occupied.push([tx,ty,w,h]);
 }
 // Repair straight connectors whose authored ends were on box corners.
 if(legacy)for(const l of layers){
   if(l[1]!=='path'||l[3]||l[4]||l[8]||l[9])continue;
   const match=l[7].match(/^M\s*([\d.]+)[ ,]+([\d.]+)\s*L\s*([\d.]+)[ ,]+([\d.]+)$/);
   if(!match)continue;
   const near=(x,y)=>[...named.keys()].find(b=>Math.abs(b[3]-x)<=b[5]/2+10&&Math.abs(b[4]-y)<=b[6]/2+46);
   const a=near(+match[1],+match[2]), b=near(+match[3],+match[4]);
   if(a&&b&&a!==b&&[a,b].every(v=>v[3]===v[8]&&v[4]===v[9])){
      l[7]=`M${a[3]} ${a[4]}L${b[3]} ${b[4]}`;
   }
 }
 // Keep decorative blocks behind labelled ones and out of their captions.
 const insideLabel=l=>l[1]==='box'&&!named.has(l)&&[...named.keys()].some(b=>
   Math.abs(b[3]-l[3])+l[5]/2<=b[5]/2&&Math.abs(b[4]-l[4])+l[6]/2<=b[6]/2);
 return {layers:layers.filter(l=>!used.has(l)&&!insideLabel(l)),named,labels};
}
const layouts=D.shots.map(planLayers);
function contrast(bg){
 const channels=bg.match(/[0-9a-f]{2}/ig);
 if(!channels||channels.length!==3)return '#fff';
 const [r,g,b]=channels.map(c=>{let n=parseInt(c,16)/255;return n<=.04045?n/12.92:((n+.055)/1.055)**2.4});
 return .2126*r+.7152*g+.0722*b>.179?'#101010':'#fff';
}
// A model only knows the image's description, not pixel coordinates.
// Don't let speculative highlight rectangles conceal the evidence.
function annotatedSource(shot,layout,stage,move,incoming,outgoing,palette){
 const labels=layout.labels;
 const rows=[];
 for(const l of labels){
   const width=measure(l[7],26)+44;
   let row=rows.at(-1);
   if(!row||row.width+width>572){row={width:0,items:[]};rows.push(row)}
   row.width+=width;row.items.push(l);
 }
 const rowHeight=Math.min(55,stage*.42/Math.max(1,rows.length));
 const boundary=stage-rows.length*rowHeight-14;
 // Start with the complete document. Pan only over wide raster evidence.
 const ratio=shot.ratio||1, full=V&&ratio>=1.25;
 const detail=full&&!shot.src.includes('image/svg')&&ratio>=1.5;
 const room=boundary-12;
 const zoom=detail?1+Math.min(.65,Math.max(0,room*ratio/600-1))*ease((move-.18)/.32):1;
 const w=full?600*zoom:580,h=full?Math.min(room,w/ratio):room;
 const x=detail?(600-w)*ease((move-.48)/.52):300-w/2;
 let art=`<image data-evidence="true" x="${x}" y="${(boundary-h)/2}" width="${w}" height="${h}" href="${shot.src}" preserveAspectRatio="xMidYMid meet"/>`;
 if(rows.length)art+=`<path d="M24 ${boundary}H576" stroke="${palette.gray}" stroke-opacity=".42" stroke-width="2"/><path d="M24 ${boundary}H${24+552*move}" stroke="${palette.red}" stroke-width="3"/>`;
 rows.forEach((row,i)=>{
    const slot=570/row.items.length;
    row.items.forEach((l,k)=>{
       let size=Math.min(31,rowHeight*.68);
       while(size>10&&measure(l[7],size)>slot-16)size--;
       const shade=l[2]==='red'?palette.red:palette.ink;
       art+=txt(15+slot*(k+.5),boundary+(i+.5)*rowHeight+size*.34,size,l[7],shade,'middle');
    })
 });
 return `<g opacity="${incoming*(1-outgoing)}">${art}</g>`;
}
function scene(t){
 let i=D.ends.findIndex(end=>t<end); if(i<0)i=D.shots.length-1;
 const shot=D.shots[i],prev=D.shots[i-1],next=D.shots[i+1];
 const start=D.ends[i-1]||0,duration=Math.max(.001,D.ends[i]-start);
 const f=clamp((t-start)/duration), {ink,paper,accent:red}=D.style;
 const palette={ink,paper,red,gray:'#A7A59F',white:'#FFFFFF'};
 const wide=V&&shot.src&&!shot.chart.length&&shot.ratio>=1.25;
 const stage=wide?500:shot.stageHeight===520?520:300;
 const cx=W/2,cy=wide?387:V?396:241,scale=wide?W/600:V?.78:Math.min(1.13,324/stage);
 const chars=shot.chars||[], cueAt=shot.cue?shot.text.indexOf(shot.cue):-1;
 let cue=.45,progress=0,index=0;
 for(const word of chars){
   let pos=shot.text.indexOf(word.text,index);
   if(pos<0)pos=index;
   index=pos+word.text.length;
   if(pos<=cueAt&&cueAt<index)cue=clamp((word.start-start)/duration);
   if(t>=word.start)progress=index;
 }
 if(!chars.length)progress=Math.min(shot.text.length,Math.ceil(f*shot.text.length));
 cue=Math.min(.8,Math.max(.25,cue));
 const pos=(a,b,r)=>a+(b-a)*r;
 const move=.5*ease(f/cue)+.5*ease((f-cue)/(1-cue));
 const incoming=ease((t-start)/Math.min(duration*.21,.45));
 const outgoing=next?ease((t-D.ends[i]+.23)/.23):0;
 const layout=layouts[i];
 const draw=(row,num)=>{
    const [key,tag,paint,x,y,w,h,content,x2,y2]=row,color=palette[paint];
    const same=l=>l[0]===key&&l[1]===tag&&(tag!=='text'||l[7]===content);
    const linked=(other,otherShot)=>other && (tag!=='image'||otherShot.asset===shot.asset) && !(otherShot.src&&other.labels.length)
       && other.layers.find(l=>same(l) && other.named.get(l)?.[7]===layout.named.get(row)?.[7]);
    const old=linked(layouts[i-1],prev);
    let X=pos(old?old[8]:x,pos(x,x2,move),incoming);
    let Y=pos(old?old[9]:y+9*(1-incoming),pos(y,y2,move),incoming);
    const width=pos(old?old[5]:w,w,incoming);
    const height=pos(old?old[6]:h,h,incoming);
    const alpha=(old||!prev?1:incoming)*(linked(layouts[i+1],next)?1:1-outgoing);
    let part='';
    if(tag==='box')part=`<rect x="${-width/2}" y="${-height/2}" width="${width}" height="${height}" rx="${Math.min(12,height*.18)}" fill="${color}"/>`;
    if(tag==='disc'||tag==='ring')part=`<ellipse rx="${width/2}" ry="${(height||width)/2}" fill="${tag==='disc'?color:'none'}" stroke="${color}" stroke-width="${tag==='disc'?0:3}"/>`;
    const label=layout.named.get(row);
    if(label && width>24 && height>18){
       const innerW=tag==='box'?width-16:width*.82;
       const innerH=tag==='box'?height-4:height*.54;
       const words=fit(label[7].trim(),innerW,innerH,Math.min(36,label[5]),10);
       part+=words.lines.map((line,index)=>txt(0,(index-(words.lines.length-1)/2)*words.lead+words.n*.34,words.n,line,contrast(tag==='ring'?paper:color),'middle')).join('');
    }
    if(tag==='path')part=`<path d="${esc(content)}" stroke="${color}" stroke-width="3" fill="none" stroke-linejoin="round" stroke-linecap="round" pathLength="1" stroke-dasharray="${old?1:ease((f+.05)/cue)} 1"/>`;
    if(tag==='text'){
       let size=width;
       while(size>13&&measure(content,size)>580)size--;
       const pad=measure(content,size)/2+8;
       X=Math.max(pad,Math.min(600-pad,X));
       Y=Math.max(size*.72+5,Math.min(stage-5-size*.72,Y));
       const edge=(paint==='paper'||paint==='white')?ink:palette.paper;
       part=`<g paint-order="stroke fill" stroke="${edge}" stroke-width="${Math.max(4,size*.16)}" stroke-linejoin="round">${txt(0,size*.32,size,content,color,'middle')}</g>`;
    }
    if(tag==='image'&&shot.src){
       const z=Math.min(1+.045*move,592/width,(stage-8)/height);
       X=Math.max(4+width*z/2,Math.min(596-width*z/2,X));
       Y=Math.max(4+height*z/2,Math.min(stage-4-height*z/2,Y));
       part=`<image x="${-width*z/2}" y="${-height*z/2}" width="${width*z}" height="${height*z}" href="${shot.src}" preserveAspectRatio="xMidYMid meet"/>`;
    }
    return `<g transform="translate(${X} ${Y})" opacity="${alpha}">${part}</g>`;
 };
 const priority=l=>l[1]==='text'?3:layout.named.has(l)?2:l[1]==='path'?0:1;
 let art=shot.src && (wide || layout.labels.length)
   ? annotatedSource(shot,layout,stage,move,prev?.asset===shot.asset||!prev?1:incoming,next?.asset===shot.asset?0:outgoing,palette)
   : [...layout.layers].sort((a,b)=>priority(a)-priority(b)).map(draw).join('');
 if(shot.chart.length){
    const items=shot.chart,step=Math.min(98,270/items.length);
    const base=items[0][1].endsWith('%')?100:(Math.max(...items.map(r=>parseFloat(r[1])))||1);
    const bar=Math.min(345,404-Math.max(...items.map(r=>measure(r[1],19))));
    art=items.map(([label,val],n)=>{
       const y=stage/2+(n-(items.length-1)/2)*step;
       const length=parseFloat(val)*bar/base;
       const p=ease((f+.01-n*.06)/Math.max(.32,cue));
       const fill=n===0?red:ink;
       let size=22;
       while(size>11&&measure(label,size)>155)size--;
       return `<g opacity="${1-outgoing}">${txt(166,y+7,size,label,ink,'end')}
       <rect x="180" y="${y-12}" width="${bar}" height="24" rx="4" fill="${ink}" opacity=".09"/>
       <rect x="180" y="${y-12}" width="${length*p}" height="24" rx="4" fill="${fill}"/>
       ${txt(594,y+7,19,val,fill,'end')}</g>`;
    }).join('');
 }
 const words=fit(shot.text,W-(V?118:70),V?162:86,V?29:25,16);
 let count=0;
 const subtitle=words.lines.map((line,n)=>{
   const last=count;count+=line.length;
   const end=Math.max(0,progress-last);
   return `<text x="${V?cx-16:cx}" y="${(V?708:461)+(n-(words.lines.length-1)/2)*words.lead+words.n*.34}" font-size="${words.n}" text-anchor="middle" fill="${ink}" xml:space="preserve"><tspan>${esc(line.slice(0,end))}</tspan><tspan opacity=".46">${esc(line.slice(end))}</tspan></text>`;
 }).join('');
 const label=shot.label||'';
 let cap=18;while(cap>12&&measure(label,cap)>W-(V?56:366))cap--;
 return `<svg xmlns="http://www.w3.org/2000/svg" id="scene" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" font-family="${font}" font-weight="600">
 <rect width="${W}" height="${H}" fill="${paper}"/><path opacity="${D.style.cut?1:0}" d="M${W} 0v40h-40Z" fill="${red}"/>
 ${D.logo?`<image href="${D.logo}" x="27" y="21" height="42" width="42"/>`:''}
 ${txt(D.logo?80:27,49,21,D.logo?'ProdLab':D.brand.slice(0,10),ink)}
 ${txt(W-37,49,17,(i+1)+' / '+D.parts.length,ink,'end')}
 ${txt(cx,V?134:49,cap,label,ink,'middle')}
 <g transform="translate(${cx} ${cy}) scale(${scale}) translate(-300 ${-stage/2})">
 <clipPath id="frame"><rect x="0" y="0" width="600" height="${stage}"/></clipPath><g clip-path="url(#frame)">${art}</g></g>
 <rect x="32" y="${H-(V?82:18)}" width="${W-64}" height="3" fill="#D9D4C9"/>
 <rect x="32" y="${H-(V?82:18)}" width="${(W-64)*t/D.length}" height="3" fill="${red}"/><g id="subtitles">${subtitle}</g></svg>`
}

"""
