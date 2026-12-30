const studio = (() => {
  const voiceNames = {
    system: "本机合成",
    ai: "AI 配音 · DeepSeek",
    self: "自己配音",
  };
  function options(pairs, value) {
    return pairs
      .map(
        ([v, label, enabled]) =>
          `<option value="${v}" ${enabled ? "" : "disabled"} ${value === v && enabled ? "selected" : ""}>${label}${enabled ? "" : " · 未配置"}</option>`,
      )
      .join("");
  }
  function voices(mode) {
    const preferred = S.services.voiceName || "stella";
    const names = [...new Set([preferred, "stella", "tide"])];
    if (mode === "ai") mode = "ai-" + preferred;
    return options(
      [
        ...names.map((name) => [
          ["stella", "tide"].includes(name) ? "ai-" + name : "ai",
          voiceNames.ai + " · " + esc(name),
          S.services.cloudVoice,
        ]),
        ["system", voiceNames.system, S.services.localVoice],
        ["self", voiceNames.self, true],
      ],
      mode,
    );
  }
  function providers() {
    return [["deepseek", "DeepSeek", S.services.deepseek]];
  }
  function fields() {
    return `<div class="studio-choices"><label>联网补充信源<select name="search_provider"><option value="">只用已有素材</option>${options(providers())}</select></label><label>口播<select name="voice_mode">${voices()}</select></label></div>`;
  }
  function lookup() {
    return `<section class="card studio"><form id="lookup"><select aria-label="搜索服务" name="provider">${options(providers())}</select><input aria-label="搜索关键词" name="query" maxlength="500" required placeholder="搜索新闻、产品或项目"><button class="btn primary" ${S.services.deepseek ? "" : "disabled"}>${icon("search")}搜索</button></form><div id="hits"></div></section>`;
  }
  function linkTo(url, text) {
    return /^https?:\/\//i.test(url)
      ? `<a class="more" href="${esc(url)}" rel="noopener noreferrer" target="_blank">${esc(text)} ↗</a>`
      : "";
  }
  function refs(j) {
    if (!j.references?.length) return "";
    if (!j.research?.length)
      return `<section class="card studio"><h2>检索来源</h2>${j.references.map((r, i) => linkTo(r.url, "[" + (i + 1) + "] " + r.title)).join("")}</section>`;
    const used = new Set(j.citations || []),
      read = j.research.filter((r) => r.mode === "原文节选").length;
    const display = (r) =>
      `<div class="source43"><span>${esc(r.mode)} · ${(r.text || "").length.toLocaleString()} 字符</span>${linkTo(r.url, "[" + r.ref + "] " + (r.title || j.references[r.ref - 1]?.title || r.url))}</div>`;
    const unused = j.research.filter((r) => !used.has(r.ref));
    return `<section class="card studio"><div class="hd"><h2>检索来源</h2><span class="meta">本题取材 ${j.research.length} · 读到原文 ${read} · 正文引用 ${used.size}</span></div>${j.research
      .filter((r) => used.has(r.ref))
      .map(display)
      .join(
        "",
      )}${unused.length ? `<details class="source41"><summary>未引用的材料 · ${unused.length}</summary>${unused.map(display).join("")}</details>` : ""}</section>`;
  }
  function images(j, ready) {
    return `<section class="card studio"><div class="hd"><h2>段落配图</h2>${ready ? btn("规划并制作", "illustrate", "sparkles") : ""}</div>
 <div class="gallery">${(j.illustrations || [])
   .map(
     (r, i) => `<div class="shot">
 <div class="hd"><b>第 ${r.paragraph} 段 · ${esc(r.kind)} · ${esc(r.strategy)}</b>${linkTo(r.source, "原图来源")}</div>
 ${r.url ? `<a href="${esc(r.url)}" target="_blank"><img src="${esc(r.url)}" alt="${esc(r.alt || r.kind)}"></a>` : empty("待补充原始图片")}
 <p>${esc(r.reason)}</p><small>${esc(r.note)}</small>
 <details><summary>原文与素材</summary>${esc(r.excerpt)}${linkTo(r.origin, "参考页面")}${r.prompt ? "<p>" + esc(r.prompt) + "</p>" : ""}</details>
 <div class="actions">${r.url ? download(r.url) : ""}${ready ? `<label class="btn">上传截图<input type="file" hidden data-shot="${i}" accept="image/png,image/jpeg,image/webp"></label>` : ""}</div></div>`,
   )
   .join("")}</div></section>`;
  }
  function citation(ref, mark) {
    if (!/^https?:[/][/]/i.test(ref.url)) return mark;
    const title = ref.title || ref.url;
    return `<sup><a href="${esc(ref.url)}" target="_blank" rel="noopener noreferrer" title="${esc(title)}" aria-label="${esc(mark + " " + title)}">${esc(mark)}</a></sup>`;
  }
  function inline(j) {
    let n = 0;
    return j.article
      .split("\n")
      .map((line) => {
        if (!line.trim()) return "";
        n++;
        const r = j.illustrations?.find((x) => x.paragraph === n);
        const heading = /^## +/.test(line);
        if (heading) line = line.slice(3);
        return (
          (heading ? "<h3>" : "<p>") +
          (j.tracking
            ? esc(line)
                .replace(/\x60([^\x60]+)\x60/g, "<code>$1</code>")
                .replace(/\[(\d+)\]/g, (mark, n) =>
                  j.references[n - 1]
                    ? citation(j.references[n - 1], mark)
                    : mark,
                )
            : esc(line)) +
          (heading ? "</h3>" : "</p>") +
          (r?.url
            ? `<figure class="art-inline"><img class="cover" src="${esc(r.url)}" alt="${esc(r.alt || r.kind)}"><figcaption>${esc(r.kind)} · ${esc(r.note)} ${linkTo(r.origin || r.source, "查看出处")}</figcaption></figure>`
            : "")
        );
      })
      .join("\n");
  }
  function listen(j) {
    if (!j.audio) return "";
    return (
      '<section class="card studio"><div class="hd"><h2>听口播</h2><a class="more" download href="' +
      esc(j.audio) +
      '">下载配音 · ' +
      esc(j.audio.split(".").pop().toUpperCase()) +
      '</a></div><audio aria-label="播放口播" controls preload="metadata" src="' +
      esc(j.audio) +
      '"></audio></section>'
    );
  }
  document.addEventListener(
    "play",
    (e) => {
      if (e.target.matches("video,audio"))
        document.querySelectorAll("video,audio").forEach((m) => {
          if (m !== e.target) m.pause();
        });
    },
    true,
  );
  function voice(j, ready) {
    return (
      listen(j) +
      `<div class="studio card"><div class="hd"><h2>口播与动画</h2>${j.audit?.seconds ? `<span class="meta">${j.video_cover ? "9∶16 · " : ""}${Number(j.audit.seconds).toFixed(1)} 秒</span>` : ""}${j.storyboard?.[0]?.method ? `<span class="meta">${esc(j.storyboard[0].method)} · ${j.storyboard.reduce((n, x) => n + (x.chars?.length || 0), 0)} 个时间标记</span>` : ""}${j.animation ? `<a class="more" href="${j.animation}" target="_blank">播放 HTML 动画 ↗</a>` : ""}</div>
 <div class="text">${j.storyboard?.length ? j.storyboard.map((s, i) => `<div class="shot"><b>${i + 1} · ${esc(s.label)} ${Number.isFinite(s.start) && Number.isFinite(s.end) ? s.start.toFixed(1) + "–" + s.end.toFixed(1) + " 秒" : ""}</b>${s.action ? `<p>${esc(s.action)}</p>` : ""}${s.url ? `<img src="${esc(s.url)}" alt="分镜素材" style="max-height:128px;object-position:left">` : ""}${esc(s.text)}</div>`).join("") : esc(j.script)}</div>
 ${ready && j.direction?.length ? `<details class="source41"><summary>校订分镜口播与角标</summary>${j.storyboard.map((s, i) => `<div class="shot-edit"><label>第 ${i + 1} 镜<input aria-label="第 ${i + 1} 镜口播" required maxlength="58" value="${esc(s.text)}" data-line></label><label>角标<input maxlength="36" placeholder="${esc(s.label)}" value="${esc(j.direction[i]?.caption || "")}" data-label></label></div>`).join("")}</details>` : ""}
 ${ready ? `<form id="dub"><select aria-label="配音方式" name="mode">${voices(j.voice_mode)}</select><input aria-label="上传自己的配音" name="audio" type="file" accept="audio/*,.m4a,.mp3,.wav,.webm" ${j.voice_mode === "self" ? "required" : "hidden"}><button class="btn primary">合成视频</button></form>` : ""}
 </div>`
    );
  }
  async function data(file) {
    if (!file?.size || file.size > 16 * 1024 * 1024)
      throw Error("请上传不超过 16 MB 的文件");
    return new Promise((ok, no) => {
      const r = new FileReader();
      r.onerror = () => no(Error("读取失败"));
      r.onload = () => ok(r.result.split(",")[1]);
      r.readAsDataURL(file);
    });
  }
  document.addEventListener("change", async (e) => {
    const el = e.target;
    if (el.matches("#dub select")) {
      const field = $("#dub input");
      field.required = el.value === "self";
      field.hidden = !field.required;
    }
    if (el.hasAttribute("data-shot")) {
      try {
        await act("picture", {
          id: selected().id,
          index: Number(el.dataset.shot),
          data: await data(el.files[0]),
        });
      } catch (err) {
        say(err.message);
      }
    }
  });
  document.addEventListener("submit", async (e) => {
    const f = e.target;
    if (!f.matches("#lookup,#dub")) return;
    e.preventDefault();
    const b = f.querySelector("button");
    b.disabled = true;
    try {
      const input = new FormData(f);
      if (f.matches("#dub")) {
        const mode = input.get("mode");
        const ok = await act("redub", {
          id: selected().id,
          mode,
          shots: document.querySelector(".shot-edit")
            ? [...document.querySelectorAll(".shot-edit")].map((el) => ({
                text: el.querySelector("[data-line]").value,
                label: el.querySelector("[data-label]").value,
              }))
            : undefined,
          data: mode === "self" ? await data(input.get("audio")) : "",
        });
        if (ok) go("home");
      } else {
        const hits = $("#hits");
        hits.textContent = "搜索中…";
        const res = await fetch("/api/lookup", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(Object.fromEntries(input)),
        });
        const result = await res.json();
        if (!res.ok) throw Error(result.detail);
        hits.innerHTML =
          result.results
            .map(
              (r) =>
                `<section class="hit">${linkTo(r.url, r.title)}<p>${esc(r.snippet)}</p><div class="hd"><small>${esc(r.source)} · ${esc(r.date)}</small><button class="btn">采用素材</button></div></section>`,
            )
            .join("") || "暂无结果";
        hits
          .querySelectorAll("button")
          .forEach(
            (button, i) => (button.onclick = () => create(result.results[i])),
          );
      }
    } catch (err) {
      say(err.message);
      if (f.matches("#lookup")) $("#hits").textContent = "";
    } finally {
      b.disabled = false;
    }
  });
  return { listen, fields, lookup, images, inline, voice, refs };
})();
