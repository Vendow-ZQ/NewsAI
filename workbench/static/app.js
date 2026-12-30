const getFormID = (e) => e.target.getAttribute("id");
const $ = (s) => document.querySelector(s),
  esc = (x) =>
    String(x ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
const icon = (name, size = 18) =>
  '<svg width="' +
  size +
  '" height="' +
  size +
  '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  (icons[name] || icons.circle) +
  "</svg>";
const pages = {
  compare: ["新旧对比", "files"],
  account: ["账号设定", "sliders-horizontal"],
  home: ["指挥中心", "layout-dashboard"],
  library: ["内容库", "folder-open"],
  memory: ["长期记忆", "brain"],
  trends: ["热点追踪", "radar"],
  plan: ["选题策划", "sparkles"],
  article: ["文章撰写", "file-pen-line"],
  poster: ["图片排版", "image"],
  video: ["视频编辑", "clapperboard"],
  edit: ["内容修改", "square-pen"],
  review: ["内容审查", "shield-check"],
  platform: ["平台分发", "panels-top-left"],
  analytics: ["数据复盘", "chart-no-axes-column"],
};
const agents = [
  ["小哨", "热点追踪", "trends", "#3679e7", "#d8e8ff"],
  ["小编", "选题策划", "plan", "#9a62dd", "#eee1ff"],
  ["小文", "文章撰写", "article", "#138f80", "#d2f3eb"],
  ["小图", "图片排版", "poster", "#e88e17", "#ffedc3"],
  ["小播", "视频编辑", "video", "#e86071", "#ffdee4"],
  ["小审", "内容审查", "review", "#3079d6", "#d8ecff"],
  ["小改", "内容修改", "edit", "#925cca", "#ecdeff"],
  ["小发", "平台分发", "platform", "#159baf", "#d2f4f7"],
  ["小数", "数据复盘", "analytics", "#479654", "#def3d9"],
];
let S,
  current = new URLSearchParams(location.search).get("job") || localStorage.job,
  page,
  online = true,
  timer,
  dirty = false,
  drawnVersion,
  drawnId,
  deferred = false,
  seq = 0;
const selected = () => S.jobs.find((j) => j.id === current) || S.jobs[0];
function chooseJob(id) {
  current = localStorage.job = id;
  const url = new URL(location.href);
  url.searchParams.set("job", id);
  history.replaceState(null, "", url);
  dirty = false;
  render();
}
function go(p, id) {
  if (id) {
    current = localStorage.job = id;
    const u = new URL(location.href);
    u.searchParams.set("job", id);
    history.replaceState(null, "", u);
  }
  $("#dialog").close();
  dirty = false;
  if (location.hash === "#" + p) render();
  else location.hash = p;
  document.body.classList.remove("opened");
}
function say(t) {
  $("#toast").textContent = t;
  $("#toast").classList.add("visible");
  clearTimeout(timer);
  timer = setTimeout(() => $("#toast").classList.remove("visible"), 3400);
}
async function load(force = false) {
  const n = ++seq;
  const r = await fetch("/api/state");
  if (!r.ok) throw Error("连接失败");
  const data = await r.json();
  if (n !== seq && !force) return;
  if (force || !S || S.revision !== data.revision) {
    S = data;
    if (
      force ||
      (!dirty &&
        ![...document.querySelectorAll("video,audio")].some((v) => !v.paused) &&
        !$("#dialog").open)
    )
      render();
    else {
      deferred = true;
      drawHeader();
    }
  }
}
async function act(action, payload = {}) {
  try {
    const j = S.jobs.find((j) => j.id === payload.id);
    if (j && payload.version == null)
      payload.version = j.id === drawnId ? drawnVersion : j.version;
    const r = await fetch("/api/" + action, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await r.json();
    if (!r.ok) throw Error(result.detail || "操作失败");
    dirty = false;
    if (result.id) {
      current = localStorage.job = result.id;
      const u = new URL(location.href);
      u.searchParams.set("job", result.id);
      history.replaceState(null, "", u);
      location.hash = action === "track" ? "trends" : "home";
    }
    $("#dialog").close();
    await load(true);
    say(
      {
        create: "已新建任务",
        approve: "已确认，正在生成平台版本",
        save: "已保存，正在重新制作",
        delete: "已移入回收站",
        restore: "已恢复内容",
        analyze: "已开始复盘",
        edit: "已提交修改",
      }[action] || "已保存",
    );
    return true;
  } catch (e) {
    say(e.message);
    if ($("#dialog").open) $("#dialog .err").textContent = e.message;
    return false;
  }
}
function robot(i, size = 76) {
  const [, , , c, b] = agents[i];
  const top = [
    '<path d="M42 25L50 12" stroke="' +
      c +
      '" stroke-width="3"/><circle cx="51" cy="11" r="4" fill="' +
      c +
      '"/><path d="M56 6q6 3 5 9M59 2q8 4 7 13" fill="none" stroke="' +
      c +
      '" stroke-width="2"/>',
    '<path d="M18 29Q19 12 39 12Q57 12 62 25L51 29Z"/><rect x="36" y="9" width="9" height="5" rx="2"/>',
    '<path d="M45 24Q54 4 67 10Q62 25 45 24"/><path d="M44 26L59 15" stroke="white" stroke-width="2"/>',
    '<path d="M13 29Q13 13 39 12T67 23L53 27Z"/><rect x="29" y="8" width="7" height="7" rx="3"/>',
    '<path d="M12 43V35a28 25 0 0 1 56 0v8" stroke="' +
      c +
      '" stroke-width="5" fill="none"/>',
    '<path d="M40 9l14 5v7q-2 7-14 12-12-5-14-12v-7z"/><path d="M34 18l5 4 7-8" stroke="white" fill="none" stroke-width="3"/>',
    '<path d="M23 26Q22 10 42 12T62 24L50 26Z"/><path d="M50 22L65 8" stroke="#ffae35" stroke-width="6"/>',
    '<path d="M20 24L34 9 62 17 40 26 34 17Z"/>',
    '<path d="M32 25V16M40 25V10M48 25V13" stroke="' +
      c +
      '" stroke-width="5"/>',
  ][i];
  return `<svg viewBox="0 0 80 80" width="${size}" height="${size}" class="robot"><circle cx="40" cy="40" r="40" fill="${b}"/><g fill="${c}" stroke-linecap="round"><path d="M17 73Q18 55 40 55T63 73Q41 87 17 73"/><rect x="8" y="34" width="64" height="17" rx="6"/><rect x="22" y="25" width="36" height="37" rx="15" fill="#1f344b" opacity=".24"/><rect x="13" y="21" width="54" height="38" rx="17" fill="white"/><rect x="18" y="28" width="44" height="26" rx="12" fill="#203049"/>${top}<g fill="#b5f6ff"><rect x="28" y="36" width="5" height="10" rx="2.5"/><rect x="47" y="36" width="5" height="10" rx="2.5"/></g>${i === 1 || i === 8 ? '<g stroke="#fff" fill="none" stroke-width="1.6"><circle cx="30" cy="41" r="8"/><circle cx="50" cy="41" r="8"/><path d="M38 40h4"/></g>' : ""}<path d="M37 47q3 3 6 0" stroke="white" fill="none" stroke-width="1.5"/><rect x="34" y="66" width="12" height="4" rx="2" fill="white"/></g></svg>`;
}
function drawHeader() {
  $("#mode").innerHTML =
    '<i class="dot ' +
    (online ? "ok" : "") +
    '"></i>' +
    (online ? esc(S.mode) : "连接中断");
  $("#notice").innerHTML =
    icon("bell", 21) +
    (S.jobs.some((j) => ["待审核", "待选题"].includes(j.status))
      ? "<em></em>"
      : "");
}
const btn = (txt, cmd, ic = "", primary = false) =>
  `<button class="btn ${primary ? "primary" : ""}" data-cmd="${cmd}">${ic ? icon(ic) : ""}${txt}</button>`;
const badge = (s) =>
  `<span class="tag ${s === "执行失败" ? "red" : s === "运行中" ? "blue" : s.startsWith("待") ? "amber" : "green"}">${esc(s)}</span>`;
const link = (p, t) =>
  `<a class="more" href="#${p}">${t}${icon("chevron-right", 16)}</a>`;
function picker(j, jobs = S.jobs) {
  if (!j) return "";
  const label =
    page === "trends"
      ? "切换追踪任务"
      : page === "analytics"
        ? "复盘内容"
        : "当前任务";
  const name = (x) =>
    page === "trends"
      ? x.title
      : (x.topic || x.title) + (page === "analytics" ? "　·　" + x.status : "");
  return `<select class="picker" aria-label="${label}" title="${esc(name(j))}" id="picker">${jobs.map((x) => `<option value="${esc(x.id)}" ${x.id === j.id ? "selected" : ""}>${esc(name(x))}</option>`).join("")}</select>`;
}
let lastPicker = "";
function workspaceTools(j, jobs) {
  const production = agents.some(([, , route]) => route === page);
  const slot = $("#content-picker");
  const value =
    production && !(page === "trends" && feedTab) ? picker(j, jobs) : "";
  if (lastPicker !== value) {
    slot.innerHTML = value;
    lastPicker = value;
  }
}
function control(j) {
  if (j?.phase === "media") return "正在制作";
  if (!j) return "";
  switch (j.status) {
    case "待制作":
      return (
        btn("重新撰写", "report") +
        btn("制作配图与视频", "produce", "play", true)
      );
    case "待选题":
      return btn("确认选题", "topic", "", true);
    case "待审核":
      return btn("去审核", "go:review", "", true);
    case "待发布":
      return btn("查看草稿", "go:platform", "", true);
    case "执行失败":
    case "已暂停":
      return btn("恢复任务", "resume", "play");
    case "运行中":
      return j.pause ? "暂停中" : btn("暂停", "pause", "pause");
    default:
      return btn("查看复盘", "go:analytics");
  }
}
function status(j, a) {
  if (j?.active.includes(a[0])) return ["运行中", "blue"];
  if (
    (j?.status === "待选题" && a[0] === "小编") ||
    (j?.status === "待制作" && a[0] === "小图") ||
    (j?.status === "待审核" && a[0] === "小审")
  )
    return ["待确认", "amber"];
  if (j?.done.includes(a[0])) return ["已完成", "green"];
  return ["等待中", ""];
}
function evidenceView(j) {
  const rows = j.audit?.evidence || [];
  if (!rows.length) return "";
  const refs = (ids) =>
    ids
      .map((n) => {
        const url = j.references?.[n - 1]?.url;
        return /^https?:\/\//i.test(url)
          ? `<a class="more" href="${esc(url)}" target="_blank" rel="noopener">[${n}]</a>`
          : `[${n}]`;
      })
      .join(" ");
  return `<details class="source41"><summary>证据核对 · ${new Set(rows.flatMap((r) => r.refs)).size} 个引用来源</summary>
  <div class="x-table-wrap"><table class="x-table"><thead><tr><th>段落</th><th>引用</th><th>原文节选</th><th>摘要</th><th>已留摘录的来源</th><th>配图</th></tr></thead>
  <tbody>${rows.map((r) => `<tr><td>${r.paragraph}</td>${[r.refs, r.original, r.summary, r.quoted].map((ids) => `<td>${refs(ids) || "—"}</td>`).join("")}<td>${r.images}</td></tr>`).join("")}</tbody></table></div></details>`;
}
function briefView(j) {
  if (!j.brief) return "";
  const b = j.brief;
  return `<section class="card paper"><h2>选题单</h2><dl class="brief41">${[
    ["核心问题", b.question],
    ["产品决策", b.decision],
    ["反例", b.counterpoint],
    ["视觉方案", b.visual],
  ]
    .map(([name, value]) => `<dt>${name}</dt><dd>${esc(value)}</dd>`)
    .join("")}</dl></section>
 <section class="card paper"><h2>核对材料</h2>${(j.research || [])
   .map(
     (
       r,
     ) => `<details class="source41"><summary>[${r.ref}] ${esc(r.mode)} · ${esc(r.title)}</summary>
 ${(j.proof || [])
   .filter((p) => p.ref === r.ref)
   .map((p) => `<blockquote>${esc(p.quote)}</blockquote>`)
   .join("")}
 <p class="text">${esc(r.text)}</p></details>`,
   )
   .join("")}</section>`;
}
let compareTab = "成片";
function comparePage(j) {
  const old = S.jobs.find((x) => x.id === j.baseline);
  if (!old) return empty("旧版任务不在内容库中");
  const tabs = ["成片", "文章", "配图", "审查"];
  function column(x) {
    const pics = (x.illustrations || []).filter((p) => p.url),
      shots = x.storyboard || [];
    let content;
    if (compareTab === "成片")
      content =
        (x.video ? movie(x.video) : empty(x.status)) +
        `<div class="actions">${x.video ? download(x.video) : ""}${x.animation ? `<a href="${esc(x.animation)}" class="btn" target="_blank" rel="noopener">HTML 动画 ↗</a>` : ""}</div><h3>口播稿</h3><div class="text">${esc(x.script)}</div>`;
    if (compareTab === "文章")
      content = `<div class="text">${studio.inline({ ...x, illustrations: [] })}</div>`;
    if (compareTab === "配图")
      content =
        pics
          .map(
            (p) =>
              `<figure><a href="${esc(p.url)}" target="_blank"><img loading="lazy" alt="${esc(p.alt || p.kind)}" src="${esc(p.url)}"></a><figcaption>第 ${p.paragraph} 段 · ${esc(p.kind)} · ${esc(p.note)} ${p.origin ? `<a href="${esc(p.origin)}" target="_blank" rel="noopener">查看出处 ↗</a>` : ""}</figcaption></figure>`,
          )
          .join("") || empty("暂无配图");
    if (compareTab === "审查")
      content = `<div class="text">${esc(x.review || x.status)}</div>`;
    const traces = (x.events || [])
      .map((e) => e.metrics)
      .filter((m) => m?.total != null);
    const cost = traces.length
      ? traces.reduce((a, m) => a + m.total, 0).toLocaleString("zh-CN") +
        " Token（含重跑）"
      : "Token 未记录";
    return `<section class="card paper"><div class="hd"><strong>NewsAI ${esc(x.pipeline || "4.0")}</strong><a class="more" href="?job=${x.id}#article">查看图文 ↗</a></div><h2>${esc(x.topic || x.title)}</h2><div class="compare-metrics">${pics.length} 张配图　·　${shots.length} 镜　·　${shots.filter((s) => s.url).length} 镜复用素材</div>${content}<footer class="compare-info">${esc(x.tracking?.start)} 至 ${esc(x.tracking?.end)} · ${esc(cost)}</footer></section>`;
  }
  return `<div class="actions compare-tabs">${tabs.map((t) => btn(t, "comparetab:" + t, "", compareTab === t)).join("")}</div><div class="compare41">${column(old)}${column(j)}</div>`;
}
document.addEventListener(
  "play",
  (e) => {
    if (page === "compare")
      document.querySelectorAll(".compare41 video").forEach((v) => {
        if (v !== e.target) v.pause();
      });
  },
  true,
);

function issuePage(j) {
  if (!j.pitches?.length) return "";
  const stats = j.selection,
    weights = {
      impact: "影响力",
      audience: "读者兴趣",
      fit: "账号契合",
      evidence: "证据",
    };
  return `<section class="card paper issue42"><div class="hd"><h2>本期选题</h2><span class="meta">${stats.total} 条线索 · 去重后 ${stats.unique} 条 · ${stats.shortlisted} 条入围</span></div>
 <div class="pitches42">${j.pitches
   .map((p, i) => {
     const peer = S.jobs.find(
       (x) => x.series_id === j.series_id && x.pitch_index === i,
     );
     return `<article class="${j.pitch_index === i ? "picked" : ""}"><div class="hd"><strong>0${i + 1}　${esc(p.score)} 分</strong>${peer ? badge(peer.status) : ""}</div>
 <h3>${esc(peer?.topic || p.topic)}</h3>${p.coverage ? `<div class="meta">同题 ${p.coverage.matched} 条 · 跨站覆盖 ${p.coverage.domains} 站 · 加分 ${p.coverage.bonus}</div>` : ""}<p>${esc(p.reason)}</p><div class="rank42">${Object.entries(
   weights,
 )
   .map(([k, t]) => `<span>${t} <b>${esc(p.scores[k])}</b></span>`)
   .join("")}</div>
 <details><summary>选题依据</summary><p>${esc(p.counterpoint)}</p>${p.refs.map((n) => `<a href="${esc(j.references[n - 1].url)}" target="_blank" rel="noopener">[${n}] ${esc(j.references[n - 1].title)} ↗</a>`).join("")}</details>
 <div class="actions">${peer ? `<a class="btn" href="?job=${peer.id}#${peer.article ? "article" : "home"}">${peer.article ? "查看报道" : "查看进度"}</a>${peer.video ? `<a class="btn" href="?job=${peer.id}#video">成片</a>` : ""}` : btn("撰写这篇", "commission:" + i, "file-pen-line", true)}</div></article>`;
   })
   .join(
     "",
   )}</div>${j.hits?.length ? `<details class="source41 all43"><summary>全部线索 · ${j.hits.length}</summary>${j.hits.map((r) => (/^https?:\/\//i.test(r.url) ? `<div class="source43"><span>${esc(r.source || r.group)} · ${esc(r.date || "")}</span><a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.title)} ↗</a></div>` : "")).join("")}</details>` : ""}${stats.shortfall ? `<p>${esc(stats.shortfall)}</p>` : ""}</section>`;
}
function reviewHistory(j) {
  const history = j.review_log || [];
  if (!history.length) return "";
  return `<section class="card paper"><div class="hd"><h2>审改记录</h2></div>${history
    .map(
      (x, i) =>
        `<details class="source41"><summary>第 ${i + 1} 次审查 · ${esc(x.status)}</summary><div class="actions">${[
          ["本轮成片", x.video],
          ["抽帧", x.sheet],
        ]
          .filter(([, url]) => /^\/media\/[a-zA-Z0-9_.-]+$/.test(url))
          .map(
            ([label, url]) =>
              `<a class="btn" target="_blank" rel="noopener" href="${esc(url)}">${label} ↗</a>`,
          )
          .join("")}</div><p class="text">${esc(x.review)}</p>${Object.entries(
          x.assignments || {},
        )
          .map(
            ([k, v]) =>
              `<h3>小改 → ${{ article: "小文", poster: "小图", script: "小播" }[k]}</h3><p class="text">${esc(v)}</p>`,
          )
          .join("")}</details>`,
    )
    .join("")}</section>`;
}

function planPage(j) {
  if (!j) return empty("暂无选题");
  const canPlan =
    j.status === "待选题" || (j.status === "待制作" && j.tracking);
  const title = j.topic || j.title;
  return (
    issuePage(j) +
    `<section class="card paper plan"><div class="hd"><h2>小编 · 选题策划</h2>${badge(j.status)}</div>
 ${
   canPlan
     ? `<form id="plan"><label>选题<textarea maxlength="2000" name="topic" required>${esc(title)}</textarea></label>
 <div class="actions">${j.article ? link("article", "查看当前报道") : ""}<button type="submit" class="btn primary">${j.article ? "按此选题重写" : "确认选题并撰写"}</button></div></form>`
     : `<h3>${esc(title)}</h3>${j.article ? link("article", "查看正文") : control(j)}`
 }
 <div class="plan-origin">${esc(j.tracking ? j.title : j.summary || j.source)}</div></section>${briefView(j)}${studio.refs(j)}`
  );
}
document.addEventListener("submit", async (e) => {
  if (e.target.id !== "plan") return;
  e.preventDefault();
  const j = selected(),
    topic = e.target.elements.topic.value.trim();
  if (!topic) return say("请填写选题");
  const b = e.target.querySelector("button");
  b.disabled = true;
  if (
    await act(j.status === "待选题" ? "confirm" : "report", { id: j.id, topic })
  )
    go("home");
  else b.disabled = false;
});
function wireFlow() {
  const crew = $(".crew");
  if (!crew) return;
  const box = crew.getBoundingClientRect(),
    vertical = box.width < 740;
  const points = [...crew.querySelectorAll(".agent")].map((el) => {
    const r = el.getBoundingClientRect();
    return {
      x: r.left - box.left + r.width / 2,
      y: r.top - box.top + r.height / 2,
      w: r.width,
      h: r.height,
      el,
    };
  });
  const links = [
    [0, 1],
    [1, 2],
    [1, 3],
    [1, 4],
    [2, 5],
    [3, 5],
    [4, 5],
    [5, 6],
    [6, 5],
    [5, 7],
    [7, 8],
  ];
  const svg = crew.querySelector(".wires");
  svg.innerHTML = links
    .map(([from, to]) => {
      const a = points[from],
        b = points[to],
        loop = from === 6 || to === 6;
      const yAxis = vertical
        ? from === 1 || (to === 5 && from !== 6) || (from === 5 && to === 7)
        : Math.abs(a.x - b.x) < 4;
      const shift = loop ? (to === 6 ? -9 : 9) : 0;
      const branch = from === 1 ? (to - 3) * 13 : 0;
      const mark = to === 5 && from !== 6 ? (from - 3) * 14 : 0;
      const dir = Math.sign(yAxis ? b.y - a.y : b.x - a.x);
      let x = a.x + (yAxis ? shift + branch : (a.w / 2 + 3) * dir),
        y = a.y + (yAxis ? (a.h / 2 + 2) * dir : shift + branch);
      let u = b.x + (yAxis ? shift + mark : -(b.w / 2 + 4) * dir),
        v = b.y + (yAxis ? -(b.h / 2 + 4) * dir : shift + mark);
      const path = yAxis
        ? `M${x} ${y} C${x} ${(y + v) / 2} ${u} ${(y + v) / 2} ${u} ${v}`
        : `M${x} ${y} C${(x + u) / 2} ${y} ${(x + u) / 2} ${v} ${u} ${v}`;
      const active =
        b.el.classList.contains("blue") &&
        (from !== 6 || a.el.classList.contains("green"));
      const color = active
        ? "#2268dc"
        : loop
          ? "#9c83ce"
          : a.el.classList.contains("green")
            ? "#69aa94"
            : "#bccadb";
      return `<g fill="none" stroke="${color}" stroke-width="1.7" stroke-linecap="round"><path d="${path}" class="${active ? "live-wire" : ""}"/><path transform="translate(${u} ${v}) rotate(${yAxis ? 90 * dir : dir === 1 ? 0 : 180})" d="M-5 -4L0 0L-5 4"/></g>`;
    })
    .join("");
}
const flowObserver = new ResizeObserver(wireFlow);

function board(j) {
  const stats = agents.map((a) => status(j, a));
  return `<section class="card board"><div class="hd"><h2>Agent 状态</h2><div class="legend">${[
    ["运行中", "blue"],
    ["待确认", "amber"],
    ["已完成", "green"],
    ["等待中", ""],
  ]
    .map(
      ([text, c]) =>
        `<span class="${c}"><i class="dot"></i>${text} ${stats.filter((x) => x[0] === text).length}</span>`,
    )
    .join("")}</div></div>
 <div class="crew"><svg class="wires" aria-hidden="true"></svg>${agents.map((a, i) => `<button data-cmd="agent:${i}" aria-label="${a[0]} ${a[1]} ${stats[i][0]}" title="${stats[i][0]}" class="agent ${stats[i][1]}"><span class="portrait">${robot(i)}<i></i></span><b>${a[0]}</b><span>${a[1]}</span></button>`).join("")}</div>
 <div class="task">${icon("files", 20)}${j ? picker(j) + badge(j.status) + '<div class="spacer"></div>' + control(j) : "暂无任务"}</div>
 ${j?.error ? `<div class="error">${esc(j.error)}</div>` : ""}</section>`;
}
function eventDetails(e) {
  const m = e.metrics,
    legacy = e.msg.match(/ · ([\d.]+ (?:毫秒|秒))$/);
  const duration = m
    ? m.ms < 100
      ? m.ms + " 毫秒"
      : (m.ms / 1000).toFixed(1) + " 秒"
    : legacy?.[1];
  const fmt = (n) => (n == null ? "—" : n.toLocaleString("zh-CN"));
  const unknown = m?.calls > m?.reported;
  const tokens =
    m?.total != null
      ? fmt(m.total) + (unknown ? "+" : "")
      : unknown
        ? "未返回"
        : legacy
          ? "未记录"
          : "—";
  const info = m
    ? "LLM 调用 " + m.calls + " 次，返回用量 " + m.reported + " 次"
    : "未记录用量";
  return `<span class="event-msg">${esc(legacy ? e.msg.slice(0, -legacy[0].length) : e.msg)}${e.trace ? `<button class="more" data-cmd="trace:${esc(e.trace)}">轨迹 ↗</button>` : ""}</span>
 <div class="usage" ${duration ? "" : "hidden"} title="${esc(info)}"><span>耗时 ${duration || "—"}</span><span>输入 ${fmt(m?.input)}</span><span>输出 ${fmt(m?.output)}</span><span>Token ${tokens}</span></div>
 <time title="${esc(e.time)}">${esc(e.time.slice(11))}</time>`;
}

function activity(j) {
  const rows = j?.events || [],
    metrics = rows.flatMap((e) => (e.metrics ? [e.metrics] : []));
  if (j?.live_metrics) metrics.push(j.live_metrics);
  const sum = (k) => metrics.reduce((v, m) => v + (m[k] || 0), 0);
  const partial = metrics.some((m) => m.calls > m.reported);
  const number = (k) =>
    metrics.some((m) => m[k] != null)
      ? sum(k).toLocaleString("zh-CN") + (partial ? "+" : "")
      : "—";
  const sec = Math.round(sum("ms") / 1000);
  const duration = metrics.length
    ? (sec >= 60 ? Math.floor(sec / 60) + " 分 " : "") + (sec % 60) + " 秒"
    : "—";
  return `<section class="card log"><div class="hd"><h2>运行动态</h2><span class="count43">${rows.length} 条</span></div>
 <div class="totals43" title="累计各步骤运行时间，不含等待。用量仅统计接口已返回的 Token，加号表示有未返回的用量。">${[
   ["累计耗时", duration],
   ["输入 Token", number("input")],
   ["输出 Token", number("output")],
   ["总 Token", number("total")],
 ]
   .map(([k, v]) => `<div>${k}<strong>${v}</strong></div>`)
   .join("")}</div>
 ${
   rows
     .map((e) => {
       const i = agents.findIndex((a) => a[0] === e.agent);
       return `<div class="event">${i >= 0 ? robot(i, 32) : '<span class="sys">' + icon(e.agent === "编辑" ? "user-round" : "workflow", 16) + "</span>"}<b>${esc(e.agent)}</b>${eventDetails(e)}</div>`;
     })
     .join("") || empty("暂无运行记录")
 }</section>`;
}
const labels43 = {
  call_id: "调用编号",
  motion: "画面动作",
  text: "口播",
  asset: "素材编号",
  chart: "图表",
  method: "对齐方法",
  coverage: "匹配率",
  stage: "步骤",
  account: "账号",
  memories: "记忆数",
  hits: "线索数",
  topic: "选题",
  model: "模型",
  inputs: "输入字段",
  prompt: "System Prompt",
  output: "输出",
  result: "结果",
  source: "来源",
  origin: "原文",
  url: "素材",
  file: "文件",
  group: "渠道",
  field: "产物类型",
  reason: "选择依据",
  usage: "Token",
  ms: "耗时（毫秒）",
  paragraph: "段落",
  kind: "类型",
  mode: "模式",
  length: "字符数",
  seconds: "秒数",
  samples: "抽帧",
  volume: "音量",
  warnings: "告警",
  sheet: "抽帧图",
};
async function showTrace(j, id) {
  modal("执行轨迹", '<div id="trace43">读取中…</div>');
  const root = $("#trace43");
  let last = 0;
  async function update() {
    if (!root.isConnected || !$("#dialog").open) return;
    try {
      const res = await fetch("/api/trace/" + j.id + "/" + id);
      if (!res.ok) throw Error();
      const rows = await res.json();
      if (!last) root.innerHTML = "";
      for (const row of rows.slice(last)) {
        const body = Object.entries(row.data)
          .filter(([, v]) => v != null && v !== "")
          .map(([k, v]) => {
            const name = esc(labels43[k] || k),
              text =
                typeof v === "object" ? JSON.stringify(v, null, 2) : String(v);
            if (/^(https?:\/\/|\/media\/)/i.test(text) && !text.includes(" "))
              return `<p>${name}　<a href="${esc(text)}" target="_blank" rel="noopener noreferrer">${esc(text)} ↗</a></p>`;
            return k === "prompt" || text.length > 220
              ? `<details><summary>${name} · ${text.length.toLocaleString()} 字符</summary><pre>${esc(text)}</pre></details>`
              : `<p>${name}　${esc(text)}</p>`;
          })
          .join("");
        root.insertAdjacentHTML(
          "beforeend",
          `<article><time>${esc(row.time.slice(11))}</time><b>${esc(row.action)}</b>${body}</article>`,
        );
      }
      last = rows.length;
      if (
        selected()?.id === j.id &&
        selected().status === "运行中" &&
        selected().events.find((e) => e.trace)?.trace === id
      )
        setTimeout(update, 1500);
    } catch {
      root.textContent = "无法读取执行轨迹";
    }
  }
  await update();
}
function covers43(j) {
  return j.video_cover
    ? `<section class="card paper"><h2>发布封面</h2><div class="covers43">${[
        ["视频首帧", j.video_cover],
        ["社媒图文", j.social_cover],
        ["公众号", j.wechat_cover],
      ]
        .filter(([, u]) => u)
        .map(
          ([name, u]) =>
            `<a download href="${esc(u)}"><img src="${esc(u)}" alt="${name}">${name} ↓</a>`,
        )
        .join("")}</div></section>`
    : "";
}
let lastAttempt = 0,
  fetchingFeed = false,
  sourceFilter = "";
async function refreshFeed(manual = false) {
  if (
    fetchingFeed ||
    page !== "trends" ||
    !feedTab ||
    document.hidden ||
    (!manual && (dirty || $("#dialog").open))
  )
    return;
  const age = Date.now() - Date.parse(S.feed.updated || "1970-01-01");
  if (!manual && (age < 3600000 || Date.now() - lastAttempt < 60000)) return;
  lastAttempt = Date.now();
  fetchingFeed = true;
  const el = $("#refresh-feed");
  if (el) {
    el.disabled = true;
    el.textContent = "正在刷新…";
  }
  try {
    const r = await fetch("/api/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    if (!r.ok) throw Error("刷新失败，保留上次的信源");
    await load();
    if (page === "trends" && $("#feed-list"))
      $("#feed-list").innerHTML = feedRows();
  } catch (e) {
    say(e.message);
  } finally {
    fetchingFeed = false;
    if ($("#refresh-feed")) {
      $("#refresh-feed").disabled = false;
      $("#refresh-feed").textContent = "刷新信源";
    }
  }
}
setInterval(() => refreshFeed(), 60000);
document.addEventListener("visibilitychange", () => refreshFeed());
function feedRows() {
  const sources = [...new Set(S.trends.map((t) => t.source))];
  if (!sources.includes(sourceFilter)) sourceFilter = "";
  const filter = ["", ...sources]
    .map(
      (s) =>
        `<option value="${esc(s)}" ${s === sourceFilter ? "selected" : ""}>${esc(s || "全部信源")}</option>`,
    )
    .join("");
  return (
    `<div class="hd feed-bar"><h2>信源动态</h2><small>${S.feed.updated ? "更新于 " + esc(S.feed.updated.replace("T", " ")) : "尚未同步"}${S.feed.errors?.length ? " · 暂无更新 " + esc(S.feed.errors.join("、")) : ""}</small><div class="spacer"></div><select id="feed-filter" aria-label="筛选信源">${filter}</select><button class="btn" id="refresh-feed" data-cmd="sync">${fetchingFeed ? "正在刷新…" : "刷新信源"}</button></div>` +
    S.trends
      .map((t, i) => [t, i])
      .filter(([t]) => !sourceFilter || sourceFilter === t.source)
      .map(
        ([t, i], n) =>
          `<div class="feed-item"><a class="trend" href="${esc(t.url)}" rel="noopener noreferrer" target="_blank"><b>${String(n + 1).padStart(2, "0")}</b><span><strong>${esc(t.title)} ↗</strong><small>${esc(t.source)} · ${esc(t.date)}${t.score == null ? "" : " · " + esc(t.score) + (t.source === "GitHub" ? " Stars" : " 分")}</small></span></a><button class="btn" data-cmd="trend:${i}">采用素材</button></div>`,
      )
      .join("")
  );
}
let feedTab = false,
  channel = "";
function trackingDialog() {
  const cfg = S.tracker;
  modal(
    "新建追踪任务",
    `<form id="tracking">
 <div class="quick">${[7, 14, 30].map((n) => `<button type="button" class="btn" data-period="${n}">近 ${n} 天</button>`).join("")}</div>
 <div class="dates"><label>开始日期<input required name="start" type="date" max="${cfg.today}"></label><label>结束日期<input required name="end" type="date" max="${cfg.today}" value="${cfg.today}"></label></div>
 <label>主题（可选）<input maxlength="90" name="topic" placeholder="留空自动追踪 AI 产品、技术与功能"></label>
 <div class="quick">${["世界模型", "具身智能", "智能体"].map((v) => `<button type="button" class="btn" data-interest="${v}">${v}</button>`).join("")}</div>
 <fieldset><legend>追踪信源</legend>${cfg.groups.map((g) => `<label><input type="checkbox" name="groups" value="${esc(g)}" checked>${esc(g)}</label>`).join("")}</fieldset>
 <details><summary>机构与研究员</summary><p>${cfg.labs.map(esc).join(" · ")} · GRM（关键词）</p>
 <label>机构 X 账号<textarea name="official" rows="2">${esc(cfg.official)}</textarea></label>
 <label>研究员 X 账号<textarea name="people" rows="2">${esc(cfg.people)}</textarea></label>
 <p>${cfg.xapi ? "X 全量搜索接口已配置" : "X 仅查公开索引，完整历史搜索需配置 X_BEARER_TOKEN"}</p></details>
 <div class="hd"><button type="button" class="more" id="manual-create">手动录入素材</button><button class="btn primary" type="submit">${icon("radar")}开始追踪</button></div>
 </form>`,
  );
  const f = $("#tracking");
  function period(n) {
    const day = new Date(cfg.today + "T00:00:00Z");
    day.setUTCDate(day.getUTCDate() - n + 1);
    f.elements.start.value = day.toISOString().slice(0, 10);
    f.elements.end.value = cfg.today;
    f.querySelectorAll("[data-period]").forEach((a) =>
      a.classList.toggle("selected", +a.dataset.period === n),
    );
  }
  period(14);
  f.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.period) period(+b.dataset.period);
    if (b.dataset.interest) f.elements.topic.value = b.dataset.interest;
    if (b.id === "manual-create") create();
  };
  f.onchange = (e) => {
    if (e.target.type === "date")
      f.querySelectorAll("[data-period]").forEach((a) =>
        a.classList.remove("selected"),
      );
  };
  f.onsubmit = async (e) => {
    e.preventDefault();
    const data = new FormData(f),
      groups = data.getAll("groups");
    if (!groups.length || data.get("start") > data.get("end")) {
      $("#dialog .err").textContent = "请检查日期和信源";
      return;
    }
    e.submitter.disabled = true;
    feedTab = false;
    channel = "";
    if (!(await act("track", { ...Object.fromEntries(data), groups })))
      e.submitter.disabled = false;
  };
}
const trackingJobs = () => S.jobs.filter((x) => x.tracking);
function trackPage(j) {
  const tabs = `<div class="hd t-tabs"><button data-cmd="tracktab" class="btn ${feedTab ? "" : "selected"}">追踪任务</button><button data-cmd="feedtab" class="btn ${feedTab ? "selected" : ""}">信源动态</button></div>`;
  if (feedTab) return tabs + studio.lookup() + trends();
  if (!j) return tabs + empty("新建任务，选择要追踪的日期和信源");
  const cfg = j.tracking,
    all = j.hits || [],
    cov = j.coverage || {};
  if (!cfg.groups.includes(channel)) channel = "";
  const items = all.filter((x) => !channel || x.group === channel);
  return (
    tabs +
    `<section class="card scan"><div class="hd"><h2>${esc(cfg.topic || "AI 产品、技术与功能")}</h2>${badge(j.status)}</div><div class="meta">${cfg.start} — ${cfg.end} · 北京时间 · ${all.length} 条线索</div>
 <div class="channels">${cfg.groups
   .map((g) => {
     const v = cov[g],
       pending = !v || v.finished < v.total;
     let text = pending
       ? "检索中"
       : !v.total
         ? "未配置"
         : v.failed === v.total
           ? "请求失败"
           : v.count + " 条" + (v.failed ? " · 部分失败" : "");
     if (pending && j.status !== "运行中") text = "未完成";
     return `<button class="${channel === g ? "selected" : ""}" data-channel="${esc(g)}"><b>${esc(g)}</b><span>${text}</span></button>`;
   })
   .join("")}</div>
 <details><summary>查看检索明细</summary>${Object.entries(cov)
   .map(([g, x]) => `<p><b>${esc(g)}</b>　${x.details.map(esc).join("　")}</p>`)
   .join("")}</details>
 ${j.error ? `<div class="error">${esc(j.error)}</div>` : ""}
 <div class="hd"><strong>${esc(j.article ? j.topic : j.agent ? j.agent + " 正在处理" : j.title)}</strong><div class="actions">${j.article ? btn("阅读报道", "view:" + j.id, "file-text", true) : btn("查看进度", "job:" + j.id)}</div></div>
 </section>
 <section class="card trends"><div class="hd"><h2>${esc(channel || "全部线索")} · ${items.length}</h2>${channel ? '<button class="more" data-channel="">显示全部</button>' : ""}</div>
 ${items.map((r, i) => `<div class="feed-item"><a class="trend" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer"><b>${i + 1}</b><span><strong>${esc(r.title)} ↗</strong><small>${esc(r.source)} · ${esc(r.date)}${r.publisher ? " · " + esc(r.publisher) : ""}</small></span></a><button class="btn" data-hit="${all.indexOf(r)}" data-key="${j.id}">采用素材</button></div>`).join("") || empty(j.status === "运行中" ? "正在汇总线索" : "没有符合日期和主题的条目")}</section>`
  );
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-channel],[data-hit]");
  if (!b) return;
  if (b.hasAttribute("data-hit"))
    return create(
      S.jobs.find((j) => j.id === b.dataset.key).hits[b.dataset.hit],
    );
  channel = channel === b.dataset.channel ? "" : b.dataset.channel;
  render();
});

function trends() {
  queueMicrotask(() => refreshFeed());
  return (
    '<section class="card trends" id="feed-list">' + feedRows() + "</section>"
  );
}
document.addEventListener("change", (e) => {
  if (e.target.id === "feed-filter") {
    sourceFilter = e.target.value;
    dirty = false;
    $("#feed-list").innerHTML = feedRows();
  }
});
function collection() {
  return `<section class="card"><div class="hd"><h2>全部内容 · ${S.jobs.length}</h2>${btn("回收站 · " + S.trash.length, "trash")}</div>
 ${S.jobs.map((j) => `<div class="feed-item"><button class="row" data-cmd="view:${j.id}">${j.poster ? `<img src="${esc(j.poster)}" alt="">` : icon("file-text", 30)}<span><b>${esc(j.topic || j.title)}</b><small>${esc(j.source)} · ${esc(j.updated.replace("T", " "))}</small></span>${badge(j.status)}</button><div class="lib-tools">${btn("查看", "view:" + j.id)}<button class="btn remove-story" data-cmd="delete:${j.id}" ${j.status === "运行中" ? 'disabled title="请先暂停任务"' : ""}>删除</button></div></div>`).join("") || empty("暂无内容")}</section>`;
}
function viewStory(id) {
  const j = S.jobs.find((x) => x.id === id);
  if (!j) return;
  if (j.tracking && !j.article) {
    feedTab = false;
    return go("trends", id);
  }
  if (!j.article)
    return modal(
      "内容详情",
      `<h2>${esc(j.topic || j.title)}</h2><p>${badge(j.status)}</p><div class="text">${esc(j.summary || j.error || "暂未生成正文")}</div><div class="actions">${j.url ? `<a href="${esc(j.url)}" target="_blank" rel="noopener">查看原文 ↗</a>` : ""}${btn("查看进度", "job:" + id)}</div>`,
    );
  const u = new URL(location.href);
  u.searchParams.set("job", id);
  history.replaceState(null, "", u);
  go("article", id);
}

function empty(t) {
  return '<div class="empty">' + icon("inbox", 40) + esc(t) + "</div>";
}
function library(js) {
  return js.length
    ? '<section class="card">' +
        js
          .map(
            (j) =>
              `<button class="row" data-cmd="job:${j.id}">${j.poster ? `<img src="${j.poster}">` : icon("file-text", 32)}<span><b>${esc(j.topic || j.title)}</b><small>${esc(j.source)} · ${j.updated.replace("T", " ")}</small></span>${badge(j.status)}${icon("chevron-right")}</button>`,
          )
          .join("") +
        "</section>"
    : empty("暂无内容");
}
function article(j) {
  return `<section class="card paper reader43"><h2>${esc(j.topic || j.title)}</h2>${j.wechat_cover ? `<img class="cover" src="${esc(j.wechat_cover)}" alt="公众号封面">` : ""}<div class="meta">${esc(j.account.name)} · 稿件版本 ${j.history.length} · ${esc(j.mode)} ${j.url ? `<a href="${esc(j.url)}" target="_blank" rel="noopener">查看来源 ↗</a>` : ""}</div><div class="text">${studio.inline(j)}</div></section>`;
}
function movie(url, poster) {
  return `<video controls preload="metadata" playsinline ${poster ? `poster="${esc(poster)}"` : ""} src="${esc(url)}${poster ? "" : "#t=0.1"}"></video>`;
}
function download(url) {
  return `<a href="${url}" download class="btn">${icon("download")}下载</a>`;
}
function work(j) {
  if (!j) return empty("先新建一项任务");
  if (page === "compare") return comparePage(j);
  if (page === "plan") return planPage(j);
  const ready = ["待审核", "待发布"].includes(j.status);
  const missing = () =>
    j.status === "运行中"
      ? `<section class="card paper"><div class="hd"><h2>${esc(j.agent || "系统")} · ${esc(j.events[0]?.msg || j.status)}</h2>${control(j)}</div></section>` +
        activity(j)
      : '<section class="card">' +
        empty("当前任务 · " + j.status) +
        '<div class="center">' +
        control(j) +
        "</div></section>";
  if (!j.article) return missing();
  const imgs = () => (j.poster ? `<img class="cover" src="${j.poster}">` : "");
  switch (page) {
    case "article":
      return (
        '<div class="actions library-nav">' +
        link("library", "内容库") +
        (j.pitches ? link("plan", "本期选题") : "") +
        (j.baseline ? link("compare", "新旧对比") : "") +
        (j.tracking && j.status !== "运行中"
          ? btn("同源重跑", "replay", "refresh-cw")
          : "") +
        (j.poster ? link("poster", "配图") : "") +
        (j.video ? link("video", "视频") : "") +
        control(j) +
        "</div>" +
        studio.listen(j) +
        article(j) +
        studio.refs(j) +
        (ready
          ? '<div class="center">' +
            btn("编辑正文", "go:edit", "pencil", true) +
            "</div>"
          : "")
      );
    case "poster":
      return j.poster
        ? studio.images(j, ready) +
            `<div class="card paper">${imgs()}<div class="center">${download(j.poster)}${ready ? btn("重新生成", "poster", "refresh-cw") : ""}</div></div>`
        : missing();
    case "video":
      return j.video
        ? `<div class="card paper">${movie(j.video, j.video_cover)}<div class="center">${download(j.video)}${ready ? btn("重新生成", "script", "refresh-cw") : ""}</div></div>${covers43(j)}${studio.voice(j, ready)}`
        : missing();
    case "review":
      return j.review
        ? `<section class="card paper review-only"><h2>小审 · 审查结果</h2>${j.review_log?.length ? `<p class="meta">稿件版本 ${j.history.length}　·　模型审查 ${j.review_log.length} 次　·　自动返修 ${j.review_log.filter((r) => r.assignments).length} 次</p>` : ""}<div class="text">${esc(j.review)}</div>${evidenceView(j)}${j.audit?.sheet ? `<details class="source41"><summary>媒体抽帧 · ${j.audit.samples} 帧</summary><img class="cover" src="${esc(j.audit.sheet)}" alt="抽帧检查"></details>` : ""}<div class="actions">${ready ? btn("修改内容", "go:edit") : ""}${j.status === "待审核" ? btn("确认并生成平台草稿", "approve", "check", true) : badge(j.status)}</div></section>` +
            reviewHistory(j)
        : missing() + reviewHistory(j);
    case "edit":
      return `<section class="card paper"><div class="hd"><h2>正文</h2>${link("review", "查看审查意见")}<select id="history">${j.history
        .map(
          (v, i) =>
            `<option value="${i}">第 ${i + 1} 版 · ${esc(v.by)}</option>`,
        )
        .reverse()
        .join(
          "",
        )}</select></div><input id="headline" aria-label="标题" value="${esc(j.topic)}" ${ready ? "" : "readonly"}><textarea id="draft" ${ready ? "" : "readonly"}>${esc(j.article)}</textarea>${ready ? '<label>校订口播稿<textarea id="voice" placeholder="留空由小播重新撰写，每行一个镜头">' + esc(j.script) + "</textarea></label>" + btn("保存并更新素材", "save", "check", true) : ""}${ready ? '<details class="source41"><summary>交给小改</summary><textarea id="feedback" placeholder="指出需要修改的段落和具体问题"></textarea>' + btn("提交修改", "edit", "send", true) + "</details>" : badge(j.status)}</section>`;
    case "platform":
      const wechat = j.article
        ? `<section class="card paper"><div class="hd"><h2>公众号图文</h2><div class="actions"><a class="btn" download href="/api/wechat/${j.id}/md">下载 Markdown</a><a class="btn primary" download href="/api/wechat/${j.id}/zip">图文包 ZIP</a></div></div><details class="source41"><summary>${esc(j.topic || j.title)}</summary>${j.wechat_cover ? `<img class="cover" alt="公众号封面" src="${esc(j.wechat_cover)}">` : ""}<div class="text">${studio.inline(j)}</div></details></section>`
        : "";
      return (
        wechat +
        (j.distribution
          ? `<div class="platform">${Object.entries(j.clips)
              .map(
                ([p, v]) =>
                  `<section class="card paper"><div class="hd"><h2>${esc(p)}</h2>${download(v)}</div>${movie(v)}</section>`,
              )
              .join(
                "",
              )}</div><section class="card paper"><h2>平台文案</h2><div class="text">${esc(j.distribution)}</div>${j.status === "待发布" ? btn("登记已在外部发布", "publish", "check") : badge(j.status)}</section>`
          : wechat && j.status !== "运行中"
            ? ""
            : missing())
      );
  }
}
function render() {
  if (!S) return;
  page = Object.hasOwn(pages, location.hash.slice(1))
    ? location.hash.slice(1)
    : "home";
  $("#app").dataset.page = page;
  document.title = pages[page][0] + " · NewsAI";
  const jobs = page === "trends" ? trackingJobs() : S.jobs;
  const j = jobs.find((x) => x.id === current) || jobs[0];
  workspaceTools(j, jobs);
  drawnId = j?.id;
  drawnVersion = j?.version;
  deferred = false;
  drawHeader();
  $("#nav").innerHTML = Object.entries(pages)
    .filter(([k]) => k !== "compare")
    .map(
      ([k, [t, i]]) =>
        (k === "trends" ? "<hr>" : "") +
        `<a href="#${k}" class="${k === page ? "on" : ""}">${icon(i, 20)}${t}${k === "review" && S.jobs.some((x) => x.status === "待审核") ? "<b>" + S.jobs.filter((x) => x.status === "待审核").length + "</b>" : ""}</a>`,
    )
    .join("");
  const header = `<div class="title"><h1>${pages[page][0]}</h1><div class="spacer"></div>${page === "compare" ? link("article", "返回图文") : page === "memory" ? btn("添加记忆", "memory-add", "plus", true) : ""}${["home", "library", "trends"].includes(page) ? btn("新建任务", "new", "plus", true) : ""}</div>`;
  $("#app").innerHTML =
    header +
    (page === "home"
      ? board(j) + '<div class="lower">' + activity(j) + "</div>"
      : page === "trends"
        ? trackPage(j)
        : page === "library"
          ? collection()
          : ["memory", "account", "analytics"].includes(page)
            ? extra(page)
            : work(j));
  flowObserver.disconnect();
  if ($(".crew")) flowObserver.observe($(".crew"));
}
function modal(title, body) {
  const d = $("#dialog");
  d.innerHTML =
    '<div class="hd"><h2>' +
    esc(title) +
    '</h2><button data-cmd="close">' +
    icon("x", 22) +
    "</button></div>" +
    body +
    '<div class="err"></div>';
  if (!d.open) d.showModal();
}
function create(t = {}) {
  modal(
    "录入素材",
    `<form id="create"><label>选题标题<input required name="title" maxlength="500" placeholder="输入标题或研究方向" value="${esc(t.title)}"></label><label>素材<textarea name="summary" maxlength="10000" placeholder="粘贴原文、摘要或写作要求">${esc(t.summary)}</textarea></label><label>来源链接<input name="url" type="url" value="${esc(t.url)}" placeholder="https://"></label>${studio.fields()}<details><summary>指定原始素材</summary><div id="evidence"></div><button class="btn" type="button" id="addSource">添加来源</button></details><input type="hidden" name="source" value="${esc(t.source)}"><div class="actions">${btn("从热点选择", "go:trends")}<button class="btn primary">开始策划</button></div></form>`,
  );
  $("#addSource").onclick = () => {
    if ($("#evidence").children.length >= 8) return;
    const row = document.createElement("div");
    row.className = "shot";
    row.innerHTML =
      '<input required maxlength="90" placeholder="正文关键词" aria-label="正文关键词"><select aria-label="素材类型"><option>GitHub</option><option>网页截图</option><option>信源配图</option><option>产品截图</option><option>X 原帖</option></select><input type="url" required placeholder="https://" aria-label="素材出处"><button type="button" class="btn">移除</button>';
    row.querySelector("button").onclick = () => row.remove();
    $("#evidence").append(row);
  };
}
function search() {
  modal(
    "搜索",
    '<input id="query" placeholder="搜索任务与热点"><div id="results"></div>',
  );
  $("#query").oninput = () => {
    const q = $("#query").value.trim().toLowerCase();
    $("#results").innerHTML =
      library(
        S.jobs.filter((j) =>
          (j.title + j.topic + j.article).toLowerCase().includes(q),
        ),
      ) +
      S.trends
        .map((t, i) =>
          t.title.toLowerCase().includes(q)
            ? `<a class="row" href="${esc(t.url)}" target="_blank" rel="noopener noreferrer">${esc(t.title)} ↗</a>`
            : "",
        )
        .join("");
  };
  $("#query").oninput();
}
$("#menu").innerHTML = icon("menu", 22);
$("#menu").onclick = () =>
  document.body.classList.toggle(
    matchMedia("(max-width:900px)").matches ? "opened" : "collapsed",
  );
$("#search").innerHTML =
  icon("search", 20) + "<span>搜索任务、内容和热点</span><kbd>⌘ K</kbd>";
$("#search").onclick = search;
$("#notice").onclick = () =>
  modal(
    "待我处理",
    library(
      S.jobs.filter((x) =>
        ["待审核", "待选题", "已暂停", "执行失败"].includes(x.status),
      ),
    ),
  );
document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    search();
  }
});
document.addEventListener("input", (e) => {
  if (e.target.closest("main")) dirty = true;
});
document.addEventListener("change", (e) => {
  if (getFormID(e) === "picker") {
    if (page === "trends") channel = "";
    chooseJob(e.target.value);
    window.scrollTo(0, 0);
  }
  if (getFormID(e) === "history")
    $("#draft").value = selected().history[e.target.value].article;
});
document.addEventListener("submit", (e) => {
  if (!["create", "topic"].includes(getFormID(e))) return;
  e.preventDefault();
  act(getFormID(e) === "topic" ? "confirm" : "create", {
    ...Object.fromEntries(new FormData(e.target)),
    evidence: [...e.target.querySelectorAll("#evidence .shot")].map((row) => ({
      match: row.children[0].value.trim(),
      kind: row.children[1].value,
      url: row.children[2].value.trim(),
    })),
  });
});
document.addEventListener("click", async (e) => {
  if (e.target.closest("aside a")) document.body.classList.remove("opened");
  const b = e.target.closest("[data-cmd]");
  if (!b) return;
  e.preventDefault();
  const [cmd, arg] = b.dataset.cmd.split(":"),
    j = selected();
  if (cmd === "close") return $("#dialog").close();
  if (cmd === "commission") {
    b.disabled = true;
    if (!(await act("commission", { id: j.id, index: Number(arg) })))
      b.disabled = false;
    return;
  }
  if (cmd === "comparetab") {
    compareTab = arg;
    return render();
  }

  if (cmd === "replay")
    return modal(
      "同源重跑",
      `<p>保留当前版本和信源，新建任务并按新版流程重新选题、撰写。将使用当前模型额度。</p><div class="actions">${btn("取消", "close")}${btn("新建并撰写", "replaynow", "", true)}</div>`,
    );
  if (cmd === "replaynow") {
    b.disabled = true;
    if (!(await act("replay", { id: j.id }))) b.disabled = false;
    return;
  }
  if (cmd === "go") return go(arg);
  if (cmd === "memory-add") {
    modal(
      "添加记忆",
      `<form class="x-form" data-x-action="memory">
          <textarea aria-label="记忆内容" name="text" maxlength="20000" rows="3" required placeholder="记录写作偏好、选题经验或复盘结论…"></textarea>
          <div class="x-actions"><button class="btn primary">${icon("bookmark")}保存记忆</button></div>
        </form>`,
    );
    $("#dialog textarea").focus();
    return;
  }
  if (cmd === "new") return trackingDialog();
  if (cmd === "tracktab" || cmd === "feedtab") {
    feedTab = cmd === "feedtab";
    dirty = false;
    return render();
  }
  if (
    cmd === "produce" &&
    !confirm("使用当前报道继续生成配图、配音和视频，并提交小审？")
  )
    return;
  if (cmd === "sync") return refreshFeed(true);
  if (cmd === "view") return viewStory(arg);
  if (cmd === "trash")
    return modal(
      "回收站",
      S.trash
        .map(
          (t) =>
            `<div class="row"><span>${esc(t.title)}</span>${btn("恢复", "restore:" + t.id)}</div>`,
        )
        .join("") || empty("暂无已删除内容"),
    );
  if (cmd === "restore" || cmd === "delete") {
    const item = (cmd === "restore" ? S.trash : S.jobs).find(
      (t) => t.id === arg,
    );
    if (!item) return;
    if (
      cmd === "delete" &&
      !confirm(
        "将《" +
          (item.topic || item.title) +
          "》移入回收站？可恢复文章、素材和复盘数据。",
      )
    )
      return;
    b.disabled = true;
    await act(cmd, { id: arg, version: item.version });
    b.disabled = false;
    return;
  }
  if (cmd === "trend") return create(S.trends[arg]);
  if (cmd === "job") {
    const x = S.jobs.find((t) => t.id === arg);
    if (x.status === "待制作") return viewStory(arg);
    return go(
      {
        待审核: "review",
        待发布: "platform",
        已发布: "analytics",
        已复盘: "analytics",
      }[x.status] || "home",
      arg,
    );
  }
  if (cmd === "trace") return showTrace(j, arg);
  if (cmd === "topic")
    return modal(
      "确认选题",
      `<form id="topic"><input type="hidden" name="id" value="${j.id}"><textarea name="topic" required>${esc(j.topic)}</textarea><div class="text">${esc(j.summary)}</div><button class="btn primary">开始生产</button></form>`,
    );
  if (cmd === "agent") {
    const a = agents[arg],
      st = status(j, a);
    return modal(
      a[0] + " · " + a[1],
      `<div class="center">${robot(+arg, 100)}${badge(st[0])}</div>${
        j
          ? j.events
              .filter((e) => e.agent === a[0])
              .map(
                (e) =>
                  '<div class="text">' +
                  e.time.slice(11) +
                  "　" +
                  esc(e.msg) +
                  "</div>",
              )
              .join("")
          : ""
      }<div class="center">${btn("打开" + pages[a[2]][0], "go:" + a[2], "arrow-right", true)}</div>`,
    );
  }
  if (
    cmd === "publish" &&
    !confirm("确认已经在外部平台发布？此操作只登记状态，不会发送内容。")
  )
    return;
  const p = cmd === "refresh" ? {} : { id: j.id };
  if (cmd === "save") {
    p.article = $("#draft").value;
    p.topic = $("#headline").value;
    if ($("#voice").value !== j.script) p.script = $("#voice").value;
    if (
      p.article.trim() === j.article.trim() &&
      p.topic.trim() === j.topic.trim() &&
      p.script === undefined
    )
      return say("没有需要保存的更改");
  }
  if (cmd === "edit") p.feedback = $("#feedback").value;
  b.disabled = true;
  if (cmd === "refresh") b.textContent = "正在获取…";
  const ok = await act(cmd, p);
  b.disabled = false;
  if (
    ok &&
    [
      "produce",
      "illustrate",
      "approve",
      "resume",
      "edit",
      "save",
      "poster",
      "script",
    ].includes(cmd)
  )
    go("home");
  if (cmd === "refresh" && !ok) render();
});
window.addEventListener("hashchange", () => {
  dirty = false;
  render();
  window.scrollTo(0, 0);
});
$("#dialog").addEventListener("close", () => {
  if (deferred && !dirty) render();
});
const stream = new EventSource("/api/events");
stream.onmessage = () => load().catch(() => say("同步失败"));
stream.onerror = () => {
  online = false;
  if (S) drawHeader();
};
stream.onopen = () => {
  online = true;
  if (S) drawHeader();
};
load(true).catch(() => say("无法连接工作台"));
