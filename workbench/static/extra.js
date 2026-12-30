/* Account, editorial memory and per-story analytics. */
function extra(page) {
  return newsExtras.views[page]?.() || "";
}

const newsExtras = (() => {
  const txt = (value) => esc(String(value ?? ""));
  const number = (n) => n.toLocaleString("zh-CN");
  const panelTitle = (name, label, right = "") =>
    `<div class="x-heading"><h2>${icon(name, 20)}${label}</h2>${right}</div>`;
  const platforms = ["公众号", "小红书", "抖音", "视频号", "B站"];
  const counts = { views: "阅读 / 播放", likes: "点赞", saves: "收藏" };
  const today = () => {
    const local = new Date();
    return new Date(local.getTime() - local.getTimezoneOffset() * 60000)
      .toISOString()
      .slice(0, 10);
  };

  function account() {
    const doc = S.guide;
    const tpl = document.createElement("template");
    tpl.innerHTML = doc.html;
    const toc = [...tpl.content.querySelectorAll("h2")]
      .map(
        (h, i) =>
          `<button type="button" data-section="${i}">${txt(h.textContent)}</button>`,
      )
      .join("");
    const colors = [S.visual.paper, S.visual.ink, S.visual.accent];
    const logo = S.visual.logo
      ? '<img class="pl-logo" src="/prodlab.png" alt="ProdLab">'
      : "";
    return `<div class="guide-layout"><article class="x-panel guide">${logo}${doc.html}</article>
      <div class="guide-side"><button class="btn primary" id="edit-guide">${icon("pencil")}更改设定</button>
      ${toc ? `<nav aria-label="规范目录">${toc}</nav>` : ""}
      ${
        colors.length
          ? `<div class="palette"><b>小图与小播</b>${colors
              .slice(0, 8)
              .map(
                (hex, i) =>
                  `<div><i style="background:${hex}"></i>${["背景", "正文", "强调"][i]} ${hex}</div>`,
              )
              .join(
                "",
              )}<div>封面 ${S.visual.width} × ${S.visual.height}</div><div>${S.visual.cut ? "45° 切角" : "无切角"} · ${S.visual.logo ? "显示头像" : "隐藏头像"}</div></div>`
          : ""
      }</div></div>`;
  }
  document.addEventListener("click", (e) => {
    const jump = e.target.closest("[data-section]");
    if (jump)
      document
        .querySelectorAll(".guide h2")
        [jump.dataset.section]?.scrollIntoView({ behavior: "smooth" });
    if (e.target.closest("#edit-guide")) {
      dirty = true;
      $(".guide-layout").outerHTML =
        `<form class="x-panel guide-editor" data-x-action="account">
      <div class="hd"><h2>Markdown</h2><div class="spacer"></div><button class="btn" type="button" id="cancel-guide">取消</button><button class="btn primary" type="submit">${icon("check")}保存设定</button></div>
      <input type="hidden" name="guideVersion" value="${S.guide.version}">
      <textarea name="markdown" required aria-label="账号设定 Markdown" maxlength="50000" spellcheck="false"></textarea></form>`;
      const area = $(".guide-editor textarea");
      area.value = S.guide.markdown;
      window.scrollTo(0, 0);
      area.focus({ preventScroll: true });
    }
    if (e.target.closest("#cancel-guide")) {
      dirty = false;
      render();
    }
  });
  function modelPanel() {
    const model = S.modelInfo;
    $("#model-panel").innerHTML = `${panelTitle("cpu", "模型连接")}
    <dl><dt>文本模型</dt><dd>${txt(model.model || "未配置")}</dd>
    <dt>接口域名</dt><dd>${txt(model.host || "未配置")}</dd>
    <dt>API 密钥</dt><dd>${model.configured ? "已配置" : "未配置"}</dd></dl>
    <p>在项目根目录的 <code>client.env</code> 修改配置，保存后重启服务。</p>
    <pre class="x-code">LLM_BASE_URL=https://…/v1
LLM_API_KEY=
LLM_MODEL=</pre>`;
  }
  const toggle = document.querySelector("#mode"),
    panel = document.querySelector("#model-panel");
  toggle.onclick = () => {
    if (!S) return;
    modelPanel();
    panel.hidden = !panel.hidden;
    toggle.setAttribute("aria-expanded", String(!panel.hidden));
  };
  function closePanel() {
    panel.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
  }
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".model-wrap")) closePanel();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !panel.hidden) {
      closePanel();
      toggle.focus();
    }
  });

  function memory() {
    return `<div class="x-stack">
      <section class="x-panel">
        ${panelTitle("brain", "已保存的记忆", `<span class="x-count">${S.memories.length} 条</span>`)}
        ${
          S.memories
            .map(
              (text, index) => `<div class="x-entry">
          <span class="x-seq">${String(index + 1).padStart(2, "0")}</span>
          <div class="x-text">${txt(text)}</div>
          <button class="x-delete" data-x-remove="${index}" title="删除记忆" aria-label="删除第 ${index + 1} 条记忆">${icon("trash-2")}</button>
        </div>`,
            )
            .join("") || '<div class="x-empty">还没有保存的记忆</div>'
        }
      </section>
    </div>`;
  }

  function valid(n) {
    return (
      (typeof n === "number" || (typeof n === "string" && n.trim() !== "")) &&
      Number.isSafeInteger(Number(n)) &&
      Number(n) >= 0
    );
  }

  // A snapshot is cumulative. Never sum multiple days for one platform.
  function snapshots(records) {
    const latest = new Map();
    for (const item of records) {
      if (item.platform && item.date && !latest.has(item.platform))
        latest.set(item.platform, item);
    }
    return Array.from(latest.values());
  }

  function summary(rows) {
    return `<div class="x-totals">${Object.entries(counts)
      .map(([key, label]) => {
        const values = rows.map((item) => item[key]).filter(valid);
        const sum = values.reduce((a, b) => a + Number(b), 0);
        return `<div><span>${label}</span><strong>${values.length ? number(sum) : "—"}</strong></div>`;
      })
      .join("")}</div>`;
  }

  function chart(rows) {
    const withViews = rows
      .filter((row) => valid(row.views))
      .sort((a, b) => b.views - a.views);
    const max = Math.max(1, ...withViews.map((row) => Number(row.views)));
    return `<div class="x-bars">${
      withViews
        .map(
          (row) =>
            `<div class="x-bar"><span>${txt(row.platform)}</span>
       <div><i style="width:${(Number(row.views) * 100) / max}%"></i></div>
       <b>${number(Number(row.views))}</b></div>`,
        )
        .join("") || '<div class="x-empty">暂无平台阅读或播放数据</div>'
    }</div>`;
  }

  function metricForm(job) {
    if (!["已发布", "已复盘"].includes(job.status)) {
      return `<section class="x-panel">
        ${panelTitle("chart-column", "录入平台数据")}
        <div class="x-empty">${icon("lock", 24)}
          ${job.published ? "待当前任务结束后可继续录入" : "请先在「平台视频」确认已发布"}
        </div></section>`;
    }
    return `<section class="x-panel">
      ${panelTitle("chart-no-axes-column", "录入平台数据")}
      <form class="x-form" data-x-action="metric" data-x-id="${txt(job.id)}">
        <div class="x-fields">
          <label>平台<select name="platform">${platforms.map((p) => `<option>${p}</option>`).join("")}</select></label>
          <label>采集日期<input type="date" name="date" required value="${today()}" max="${today()}"></label>
        </div>
        ${Object.entries(counts)
          .map(
            ([key, label]) =>
              `<label>${label}<input name="${key}" type="number" min="0" max="9007199254740991" step="1" required inputmode="numeric"></label>`,
          )
          .join("")}
        <div class="x-actions"><button class="btn primary">${icon("plus")}保存数据</button></div>
      </form>
    </section>`;
  }

  function history(records) {
    if (!records.length) return "";
    return `<section class="x-panel">
      ${panelTitle("history", "采集记录")}
      <div class="x-table-wrap"><table class="x-table">
        <thead><tr><th>采集日期</th><th>平台</th><th>阅读 / 播放</th><th>点赞</th><th>收藏</th></tr></thead>
        <tbody>${records
          .map(
            (
              item,
            ) => `<tr><td>${txt(item.date)}</td><td>${txt(item.platform)}</td>
          ${Object.keys(counts)
            .map(
              (k) =>
                `<td>${valid(item[k]) ? number(Number(item[k])) : "—"}</td>`,
            )
            .join("")}
        </tr>`,
          )
          .join("")}</tbody>
      </table></div>
    </section>`;
  }

  function analytics() {
    const job = selected() || S.jobs[0];
    if (!job)
      return `<section class="x-panel"><div class="x-empty">${icon("chart-column", 32)}暂无可复盘的内容</div></section>`;
    const records = [...(job.metrics || [])]
      .reverse()
      .sort((a, b) => String(b.date).localeCompare(String(a.date)));
    const rows = snapshots(records);
    const busy = job.status === "运行中";
    const saved = job.analysis && S.memories.includes(job.analysis);
    return `<div class="x-stack">
      <div class="x-layout">
        <div class="x-stack">
          <section class="x-panel">
            ${panelTitle("chart-column", "各平台最近一次采集")}
            ${summary(rows)}
            ${chart(rows)}
          </section>
          <section class="x-panel">
            ${panelTitle(
              "sparkles",
              "小数复盘",
              `<form data-x-action="analyze" data-x-id="${txt(job.id)}"><button class="btn primary" ${rows.length && !busy ? "" : "disabled"}>${busy && job.agent === "小数" ? "复盘中…" : job.analysis ? "重新复盘" : "开始复盘"}</button></form>`,
            )}
            ${
              job.analysis
                ? `<div class="x-text">${txt(job.analysis)}</div>
              <form class="x-actions" data-x-action="remember" data-x-id="${txt(job.id)}">
                <button class="btn" ${saved ? "disabled" : ""}>${icon(saved ? "check" : "bookmark")}${saved ? "已存入长期记忆" : "存入长期记忆"}</button>
              </form>`
                : ""
            }
          </section>
        </div>
        ${metricForm(job)}
      </div>
      ${history(records)}
    </div>`;
  }

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-x-remove]");
    if (!button || button.disabled) return;
    const text = S.memories[Number(button.dataset.xRemove)];
    if (!text || !confirm("删除这条长期记忆？")) return;
    button.disabled = true;
    try {
      await act("forget", { text });
    } finally {
      button.disabled = false;
    }
  });
  document.addEventListener("submit", async (event) => {
    const form = event.target;
    if (!form.matches("form[data-x-action]")) return;
    event.preventDefault();
    const button =
      form.querySelector('button[type="submit"]') ||
      form.querySelector("button");
    if (button.disabled) return;
    let action = form.dataset.xAction;
    const values = Object.fromEntries(new FormData(form));
    for (const key of Object.keys(values)) {
      values[key] = values[key].trim();
      if (!values[key]) {
        const field = form.elements.namedItem(key);
        field.setCustomValidity("请填写内容");
        field.addEventListener("input", () => field.setCustomValidity(""), {
          once: true,
        });
        field.reportValidity();
        return;
      }
    }
    if (action === "metric") {
      const metrics =
        S.jobs.find((job) => String(job.id) === form.dataset.xId)?.metrics ||
        [];
      const duplicate = metrics.some(
        (row) => row.platform === values.platform && row.date === values.date,
      );
      if (duplicate && !confirm("该平台当天已有数据，确定覆盖并清空旧复盘？"))
        return;
      Object.keys(counts).forEach((key) => {
        values[key] = Number(values[key]);
      });
    }
    if (action === "remember") {
      action = "memory";
      values.text = S.jobs.find(
        (job) => String(job.id) === form.dataset.xId,
      )?.analysis;
      if (!values.text) return;
    } else if (form.dataset.xId) {
      values.id = form.dataset.xId;
    }
    button.disabled = true;
    try {
      await act(action, values);
    } finally {
      button.disabled = false;
    }
  });
  return { views: { account, memory, analytics } };
})();
