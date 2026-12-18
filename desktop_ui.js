// Shared navigation only in the authenticated desktop window.
(() => {
  "use strict";
  const path = location.pathname.replace(/\/$/, "") || "/";
  const event = path.match(/^\/events\/(\d+)$/);
  const header = document.querySelector(".masthead");
  const nav = header.querySelector("nav");
  const logout = document.getElementById("logout");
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
  if (logout) nav.append(logout);
  const access = document.querySelector(".practice-access");
  if (access) {
    access.querySelector('a[href="/practice"]')?.remove();
    access.querySelector("a").textContent = "查看训练记录 →";
  }

  const version = document.querySelector('meta[name="catalogue-version"]');
  const check = document.getElementById("sync-now");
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
    const refresh = async (manual = false) => {
      clearTimeout(timer);
      if (check) check.disabled = true;
      try {
        const response = await fetch("/api/sync", manual ? {
          method:"POST",headers:{"Content-Type":"application/json"},body:"{}"
        } : {cache:"no-store"});
        if (!response.ok) throw Error();
        const data = await response.json();
        const {phase} = data;
        if (check) {
          hint.textContent = [states[phase],data.version ? "目录版本 " + data.version : "",
            data.checked ? "最近成功检查 " + data.checked : ""].filter(Boolean).join("　");
          check.disabled = phase === "busy" || phase === "local";
        }
        if (version && data.version > Number(version.content)) {
          const query = document.getElementById("query");
          if (!query || query.value === query.defaultValue) return location.reload();
          if (!document.querySelector("#sync-notice")) {
            const notice = link(location.href,"有新版赛事资料，点击刷新 →");
            notice.id = "sync-notice";
            document.querySelector(".lookup").after(notice);
          }
        }
        if (phase !== "local") timer = setTimeout(refresh,phase === "busy" ? 600 : 60000);
      } catch {
        if (check) { check.disabled = false; hint.textContent = "无法读取更新状态，请重试。"; }
      }
    };
    if (check) check.onclick = () => refresh(true);
    window.addEventListener("pageshow", () => refresh());
    window.addEventListener("pagehide", () => clearTimeout(timer));
  }

  async function resume() {
    const strip = document.getElementById("resume");
    try {
      const response = await fetch("/api/plans");
      if (!response.ok) return;
      const {plans} = await response.json();
      const active = plans.find(p => p.done < p.total);
      if (!active) {
        strip.hidden = true;
        return;
      }
      const copy = document.createElement("div");
      const title = document.createElement("strong");
      title.textContent = active.name;
      const next = document.createElement("p");
      next.textContent = "下一项　" + active.nextTask;
      copy.append(title, next);
      const progress = document.createElement("span");
      progress.textContent = "已完成 " + active.done + " / " + active.total + " 项";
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
    document.querySelector(".lookup").after(strip);
    window.addEventListener("pageshow", resume);
  }
})();
