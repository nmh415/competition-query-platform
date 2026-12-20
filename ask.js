"use strict";

const form = document.getElementById("ask-form");
const input = document.getElementById("ask-input");
const statusLine = document.getElementById("ask-status");
const responseBox = document.getElementById("ask-answer");
const submit = form.querySelector("button");

function display(parts) {
  responseBox.replaceChildren();
  for (const part of parts) {
    const paragraph = document.createElement("p");
    paragraph.textContent = part.text;
    responseBox.append(paragraph);
    if (part.sources.length) {
      const list = document.createElement("ul");
      list.setAttribute("aria-label", "本段依据");
      for (const source of part.sources) {
        const item = document.createElement("li");
        const link = document.createElement("a");
        link.textContent = source.name + " ↗";
        link.href = source.url;
        link.target = "_blank";
        link.rel = "noopener";
        item.append(link);
        list.append(item);
      }
      responseBox.append(list);
    }
  }
  responseBox.hidden = false;
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (submit.disabled) return;
  const question = input.value.trim();
  if (!question) {
    statusLine.textContent = "请先写下你的问题。";
    input.focus();
    return;
  }
  if (!form.hasAttribute("action") || location.protocol === "file:") {
    statusLine.textContent = "请先运行本地网站，再从赛事目录打开详情页提问。";
    return;
  }
  submit.disabled = true;
  input.readOnly = true;
  responseBox.hidden = true;
  responseBox.replaceChildren();
  form.setAttribute("aria-busy", "true");
  statusLine.classList.remove("ask-error");
  statusLine.textContent = "正在核对本届资料，请稍候…";
  try {
    const response = await fetch(form.action, {method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify({question})});
    const result = await response.json();
    if (!response.ok) {
      statusLine.textContent = result.error || "提问未成功，请重试。";
      statusLine.classList.add("ask-error");
      return;
    }
    display(result.parts);
    statusLine.textContent = "已回答";
  } catch {
    statusLine.textContent = "暂时无法连接本地服务，问题已保留，请稍后重试。";
    statusLine.classList.add("ask-error");
  } finally {
    window.dispatchEvent(new Event("ai-finished"));
    submit.disabled = false;
    input.readOnly = false;
    form.removeAttribute("aria-busy");
  }
});

// This script loads on both web and desktop event pages, before their separate navigation bars.
function setupEventSections() {
  const main = document.querySelector('#main');
  const cover = main.querySelector('.cover');
  const sections = [
    ['guide', '赛事介绍'], ['dates', '关键日期'], ['benefits', '保研与综测'],
    ['registration', '报名指南'], ['sources', '官方资料'], ['ask', 'AI 问答']
  ];
  const grid = main.querySelector('.reading-grid');
  const sources = main.querySelector('#sources');
  grid.after(sources);
  grid.querySelector('aside').setAttribute('aria-label', '参赛信息');
  const bar = document.createElement('nav');
  bar.className = 'event-tabs';
  bar.setAttribute('aria-label', '赛事栏目');
  cover.after(bar);
  const views = sections.map(([id, label]) => {
    const link = document.createElement('a');
    link.href = '#' + id;
    link.textContent = label;
    bar.append(link);
    const panel = id === 'guide' ? grid : document.getElementById(id);
    panel.classList.add('event-panel');
    return {link, panel};
  });

  function show(scroll) {
    const target = document.getElementById(location.hash.slice(1));
    const active = views.find(v => v.panel.contains(target)) || views[0];
    for (const view of views) {
      view.panel.hidden = view !== active;
      if (view === active) view.link.setAttribute('aria-current', 'location');
      else view.link.removeAttribute('aria-current');
    }
    if (scroll && active.panel.contains(target)) bar.scrollIntoView({block:'start'});
  }
  // Preserve shareable section URLs and keep the question form mounted between visits.
  main.addEventListener('click', event => {
    const a = event.target.closest('a[href^="#"]');
    if (!a || event.button || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    const view = views.find(v => v.link.hash === a.hash);
    if (!view) return;
    event.preventDefault();
    if (a.hash !== location.hash) history.pushState(null, '', a.hash);
    show(!bar.contains(a));
    view.link.focus({preventScroll:true});
    if (bar.contains(a) && bar.getBoundingClientRect().top <= 1) bar.scrollIntoView();
  });
  window.addEventListener('hashchange', () => show(true));
  show(!!location.hash);
}

setupEventSections();
