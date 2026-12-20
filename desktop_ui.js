// Shared navigation only in the authenticated desktop window.
(() => {
  "use strict";
  const path = location.pathname.replace(/\/$/, "") || "/";
  const event = path.match(/^\/events\/(\d+)$/);
  const header = document.querySelector("header");
  const nav = header.querySelector("nav");
  const link = (href, label) => {
    const a = document.createElement("a");
    a.href = href;
    a.textContent = label;
    return a;
  };
  const home = path === "/" || path === "/index.html";
  const pages = [["/", "赛事目录"], ["/select", "AI 智能选赛"], ["/plans", "我的备赛"],
                 ["/practice", "模拟训练"], ["/settings", "应用设置"]];
  document.body.classList.add("desktop");
  if (event) {
    const shortcuts = document.createElement("div");
    shortcuts.className = "wrap event-shortcuts";
    shortcuts.append(...nav.querySelectorAll('a[href^="#"]'),
      link("/plans?event=" + event[1], "制订备赛计划 →"),
      link("/practice?event=" + event[1], "练一道题 →"));
    header.after(shortcuts);
  }
  nav.setAttribute("aria-label", "主导航");
  nav.replaceChildren(...pages.map(([href, title]) => {
    const a = link(href, title);
    if (href === (event || home ? "/" : path)) a.setAttribute("aria-current", "page");
    return a;
  }));
  const access = document.querySelector(".practice-access");
  if (access) {
    access.querySelector('a[href="/practice"]')?.remove();
    access.querySelector("a").textContent = "查看训练记录 →";
  }

  const version = document.querySelector('meta[name="catalogue-version"]');
  const check = document.getElementById("sync-now");
  let indicator;
  if (version) {
    indicator = link("/settings#cloud-panel", "检查更新中…");
    indicator.id = "catalogue-status";
    indicator.setAttribute("aria-live", "polite");
    document.querySelector(".directory-count").after(indicator);
    const search = document.querySelector("#query");
    search.setAttribute("aria-keyshortcuts", "Control+k");
  }
  if (version || check) {
    let timer;
    const hint = document.getElementById("sync-status");
    const states = {
      local: "当前使用随应用提供的赛事资料，尚未连接云端。",
      ready: "等待检查更新。", busy: "正在检查更新…",
      restricted: "赛事目录需要登录才能访问，请联系站点管理员。你仍可查询本机资料。",
      service: "云端赛事服务暂时不可用，已保留本机资料。",
      offline: "暂时无法连接云端，已保留本机资料。",
      invalid: "云端目录校验未通过，已保留本机资料。",
      storage: "未能保存更新，请检查磁盘空间或稍后重试。",
      ok: "已是最新版本。"
    };
    let manualVersion = null;
    let shownVersion = 0;
    const refresh = async (manual = false) => {
      clearTimeout(timer);
      if (check) check.disabled = true;
      if (manual) {
        manualVersion = shownVersion;
        hint.textContent = states.busy;
      }
      try {
        const response = await fetch("/api/sync", manual ? {
          method:"POST",headers:{"Content-Type":"application/json"},body:"{}"
        } : {cache:"no-store"});
        if (!response.ok) throw Error();
        const data = await response.json();
        const {phase} = data;
        if (indicator) {
          const checking = phase === "busy" || phase === "ready";
          const changed = data.version > Number(version.content);
          indicator.textContent = checking ? "检查更新中…" : phase === "ok" ?
            (changed ? "有新版资料" : "已同步 · 版本 " + data.version) :
            (phase === "offline" ? "离线 · 查看本机资料" : "本机资料 · 查看状态");
          indicator.dataset.phase = checking ? "busy" : phase;
          indicator.title = states[phase] + " 点击查看更新设置。";
        }
        if (check) {
          shownVersion = data.version;
          const updated = phase === "ok" && manualVersion !== null && data.version > manualVersion;
          if (phase !== "busy") manualVersion = null;
          hint.textContent = [updated ? "已更新赛事资料。" : states[phase],data.version ? "目录版本 " + data.version : "",
            data.checked ? "最近成功检查 " + data.checked : ""].filter(Boolean).join("　");
          check.disabled = phase === "busy" || phase === "local";
        }
        if (version && data.version > Number(version.content)) {
          const query = document.getElementById("query");
          const filtered = document.querySelector(".filter select")?.value;
          if (!filtered && query.value === query.defaultValue && document.activeElement !== query) return location.reload();
          if (!document.querySelector("#sync-notice")) {
            const notice = link(location.href,"有新版资料，保留关键词并刷新 →");
            notice.onclick = e => { e.preventDefault(); query.form.requestSubmit(); };
            notice.id = "sync-notice";
            document.querySelector(".hero").after(notice);
          }
        }
        if (phase !== "local") timer = setTimeout(refresh,phase === "busy" ? 600 : 60000);
      } catch {
        if (indicator) indicator.textContent = "本机资料 · 查看状态";
        if (check) { check.disabled = false; hint.textContent = "无法读取更新状态，请重试。"; }
      }
    };
    if (check) check.onclick = () => refresh(true);
    window.addEventListener("pageshow", () => refresh());
    window.addEventListener("pagehide", () => clearTimeout(timer));
  }

  // Only the desktop adds these notices. Keep the website's direct AI flow intact.
  if (event || ["/select", "/plans", "/practice"].includes(path)) {
    const links = [];
    const badge = document.createElement("span");
    badge.className = "ai-balance";
    nav.querySelector('a[href="/settings"]').append(badge);
    for (const note of document.querySelectorAll(".ask-intro p, .privacy-note, p.muted, p.fine")) {
      if (note.matches(".ask-intro p, .privacy-note") || /^生成时|^生成预览时|^出题会|^提交后/.test(note.textContent)) {
        const usage = link("/settings#ai-key", "查看 AI 用量");
        usage.className = "usage-link";
        note.append(usage);
        links.push(usage);
      }
    }
    const show = (text, short, low = false) => {
      badge.textContent = short;
      for (const a of links) {
        a.textContent = text;
        a.dataset.low = String(low);
      }
    };
    let generation = 0;
    async function updateUsage(force = false) {
      const current = ++generation;
      try {
        if (force) sessionStorage.removeItem("trial-balance");
        const [key, mode] = await Promise.all(["settings","trial-mode"].map(async path => {
          const response = await fetch("/api/" + path);
          if (!response.ok) throw Error();
          return response.json();
        }));
        if (current !== generation) return;
        if (!mode.preferred && key.local === "unreadable") return show("个人密钥无法读取，去设置", "请检查密钥", true);
        if (!mode.preferred && (key.local === "saved" || key.environment))
          return show("个人密钥 · 按用量付费", "个人付费");
        show("共享体验 · 云端转发", "");
        let data = JSON.parse(sessionStorage.getItem("trial-balance"));
        if (!data || Date.now() >= data.expires) {
          const response = await fetch("/api/trial");
          data = await response.json();
          if (current !== generation) return;
          if (!response.ok) return show("共享体验 · 查看服务状态", "查看额度", true);
          data.expires = Date.now() + 60000;
          sessionStorage.setItem("trial-balance", JSON.stringify(data));
        }
        if (data.message) return show(data.message + " 去设置", "体验暂停", true);
        if (path === "/practice" && data.remaining === 1 && !new URLSearchParams(location.search).has("id"))
          return show("今天还剩 1 次。出题和评价各需 1 次，可先订正已有题目。", "余 1 次", true);
        show("共享体验 · 云端转发 · 今日余 " + data.remaining + " 次", "余 " + data.remaining + " 次", data.remaining <= 1);
      } catch {
        if (current === generation) show("查看 AI 服务设置", "");
      }
    }
    window.addEventListener("pageshow", () => updateUsage());
    window.addEventListener("ai-finished", () => updateUsage(true));
  }

  async function firstSteps(strip) {
    const response = await fetch("/api/settings");
    if (!response.ok) return;
    const key = await response.json();
    const mode = await (await fetch("/api/trial-mode")).json();
    const ready = !mode.preferred && (key.local === "saved" || (key.local === "empty" && key.environment));
    const title = document.createElement("strong");
    title.textContent = "第一次使用？";
    const copy = document.createElement("div");
    copy.textContent = ready ? "选好比赛后，进入详情页制订计划。每项任务都能打卡或开始训练。" :
      "无需填密钥，选一场比赛试试 AI 问答，或按自己的兴趣智能选赛。";
    strip.classList.add("first-steps");
    strip.setAttribute("aria-label", "使用指南");
    strip.replaceChildren(title, copy, ready ? link("/plans?new=1", "制订计划 →") : link("/settings#ai-key", "查看体验额度 →"));
    strip.hidden = false;
  }

  async function resume() {
    const strip = document.getElementById("resume");
    try {
      const response = await fetch("/api/plans");
      if (!response.ok) return;
      const {plans} = await response.json();
      if (!plans.length) return await firstSteps(strip);
      strip.classList.remove("first-steps");
      strip.setAttribute("aria-label", "继续备赛");
      const active = plans.find(p => !p.total || p.done < p.total);
      if (!active) {
        strip.hidden = true;
        return;
      }
      const copy = document.createElement("div");
      const title = document.createElement("strong");
      title.textContent = active.name;
      const next = document.createElement("p");
      next.textContent = active.total ? "下一项　" + active.nextTask : "打开计划，添加第一项任务。";
      copy.append(title, next);
      const progress = document.createElement("span");
      progress.textContent = active.total ? "已完成 " + active.done + " / " + active.total + " 项" : "待添加任务";
      const meter = document.createElement("progress");
      meter.max = active.total || 1;
      meter.value = active.done;
      meter.setAttribute("aria-label", "备赛进度");
      if (active.total) progress.append(meter);
      strip.replaceChildren(copy, progress, link("/plans?id=" + active.id, "继续备赛 →"));
      strip.hidden = false;
    } catch {
      // The search and directory remain usable if the local plan cannot be loaded.
      strip.hidden = true;
    }
  }

  if (home && !new URLSearchParams(location.search).get("q")) {
    const strip = document.createElement("section");
    strip.id = "resume";
    strip.hidden = true;
    strip.setAttribute("aria-label", "继续备赛");
    document.querySelector(".hero").after(strip);
    window.addEventListener("pageshow", resume);
  }
})();
