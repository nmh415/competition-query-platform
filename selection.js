"use strict";

const $ = id => document.getElementById(id);
const form = $("selection-form");
const storageKey = "contest-selection-v2";
let options;
const ratings = new Map();
let busy = false;
let lastResult;
let ready = false;
let step = 0;
const steps = [...$("steps").querySelectorAll("button")];
const parts = [...form.querySelectorAll("[data-step]")];

function displayStep(index, focus = true) {
  step = index;
  parts.forEach(part => { part.hidden = Number(part.dataset.step) !== step; });
  steps.forEach((button, i) => {
    if (step === i) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
    button.classList.toggle("complete", i < step);
  });
  $("previous-step").hidden = step === 0;
  $("next-step").hidden = step === steps.length - 1;
  $("submit-profile").hidden = !$("next-step").hidden;
  $("problem").hidden = true;
  if (focus) {
    steps[step].focus({preventScroll:true});
    if ($("steps").getBoundingClientRect().top < 0) $("steps").scrollIntoView();
  }
}

// Keep all inputs in the form so changing steps never discards the profile.
function validateBefore(end) {
  checkMultiple();
  const invalid = parts.find(part => Number(part.dataset.step) < end && part.querySelector("input:invalid,select:invalid,textarea:invalid"));
  if (!invalid) return true;
  if (!$("result-view").hidden) {
    history.replaceState(null, "", location.pathname);
    view();
  }
  displayStep(Number(invalid.dataset.step));
  invalid.querySelector("input:invalid,select:invalid,textarea:invalid").reportValidity();
  return false;
}

function goToStep(index) {
  if (busy || index < 0 || index >= steps.length) return;
  if (index <= step || validateBefore(index)) {
    displayStep(index);
    remember();
  }
}
steps.forEach((button, i) => { button.onclick = () => goToStep(i); });
$("previous-step").onclick = () => goToStep(step - 1);
$("next-step").onclick = () => goToStep(step + 1);

function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}

function anchor(label, href, external = false) {
  const a = node("a", label);
  a.href = href;
  if (external) {
    a.target = "_blank";
    a.rel = "noopener noreferrer";
  }
  return a;
}

function collect() {
  const data = new FormData(form);
  const checked = [...$("assessments").querySelectorAll("input:checked")];
  return {year:data.get("year"), major:data.get("major"), notes:data.get("notes"),
    experience:data.get("experience"), team:data.get("team"), goals:data.getAll("goals"),
    directions:data.getAll("directions"), strengths:data.getAll("strengths"),
    abilities:Object.fromEntries(checked.map(el => [el.dataset.skill, el.value])),
    hours:Number(data.get("hours"))};
}

function restore(profile) {
  for (const el of form.elements) {
    if (!el.name || !Object.hasOwn(profile, el.name)) continue;
    const value = profile[el.name];
    if (el.type === "radio") el.checked = value === el.value;
    else if (el.type === "checkbox") el.checked = value.includes(el.value);
    else el.value = value || "";
  }
  for (const [name, level] of Object.entries(profile.abilities || {})) ratings.set(name, level);
}

function remember() {
  if (busy) return;
  try {
    sessionStorage.setItem(storageKey, JSON.stringify({profile: collect(), result: lastResult, step}));
  } catch { /* The in-memory form still works if storage is blocked. */ }
}

function choices(name, values, multi, required, skill) {
  const box = node("div", "", "choices");
  for (const text of values) {
    const label = node("label");
    const control = node("input");
    control.type = multi ? "checkbox" : "radio";
    control.name = name;
    control.value = text;
    control.required = required;
    if (skill) {
      control.dataset.skill = skill;
      control.checked = ratings.get(skill) === text;
    }
    label.append(control, document.createTextNode(text));
    box.append(label);
  }
  return box;
}

function makeChoices() {
  for (const year of options.year) form.elements.year.add(new Option(year, year));
  for (const group of form.querySelectorAll("[data-name]")) {
    const name = group.dataset.name;
    const multi = group.hasAttribute("data-multi");
    group.append(choices(name, options[name], multi, !multi));
  }
}

function updateSkills() {
  const areas = new FormData(form).getAll("directions");
  const names = [...new Set(areas.flatMap(area => options.domains[area] || []))];
  const exploring = areas.includes(options.explore);
  const hint = $("skill-hint");
  $("other-skills").open = exploring || !!form.querySelector("[name=strengths]:checked");
  hint.textContent = !areas.length ? "选好方向后，在这里评估相关能力。" :
    exploring ? "可以直接填写特长和参赛意向，AI 会从全部赛事中帮你比较。" :
    !names.length ? "这个方向暂时没有自评题，可以直接填写特长。" :
    "";
  const panel = $("assessments");
  panel.hidden = !names.length;
  panel.replaceChildren(...names.map((skill, i) => {
    const group = node("fieldset");
    group.append(node("legend", skill), choices("rating-" + i, options.levels, false, false, skill));
    return group;
  }));
  if (names.length) updateProgress();
  const matched = areas.some(a => options.covered.includes(a));
  $("coverage").textContent = "当前收录 " + options.count + " 场比赛。" +
    (areas.length && !exploring && !matched ? "所选方向暂无对应比赛，会结合你的特长比较其他方向。" :
    "兴趣用于排序，所有比赛都会参与比较。");
}

function updateProgress() {
  const panel = $("assessments");
  const total = panel.querySelectorAll("fieldset").length;
  const answered = panel.querySelectorAll("input:checked").length;
  $("skill-hint").textContent = "已评估 " + answered + " / " + total + " 项" +
    (form.querySelectorAll("[name=directions]:checked").length > 1 ? "，相同的能力只需评估一次。" : "");
}

function checkMultiple() {
  for (const group of form.querySelectorAll("[data-multi]:not([data-optional])")) {
    const valid = group.querySelector(":checked");
    group.querySelector("input").setCustomValidity(valid ? "" : "请至少选择一项。");
  }
}

function sources(event) {
  const list = node("div", "", "evidence");
  list.append(anchor("查看赛事详情 →", "/events/" + event.id));
  for (const source of event.sources) list.append(anchor(source.name + " ↗", source.url, true));
  if (!event.sources.length) list.append(node("small", "暂无官方链接"));
  return list;
}

function describe(event, main) {
  const box = node("article", "", main ? "top-reason" : "other-event");
  if (!main) {
    box.append(node("p", event.fit + "　·　" + event.status, "eyebrow"), node("h3", event.name));
  }
  if (main) box.append(node("h2", event.fit === "暂不优先" ? "为什么建议先打基础？" : "为什么选这场？"));
  box.append(node("p", event.reason, "reason"));
  const dl = node("dl", "", "analysis-grid");
  for (const [title, key] of [["已有优势","strength"],["需要补什么","gap"],["可能遇到的困难","challenge"],["与你的目标","goal"]]) {
    const row = node("div");
    row.append(node("dt", title), node("dd", event[key]));
    dl.append(row);
  }
  box.append(dl);
  const req = event.requirements;
  if (req && (req.directions.length || req.majors || req.hours)) {
    const ref = node("details", "", "skill-reference");
    ref.append(node("summary", "查看这场比赛的备赛参考"));
    if (req.directions.length) ref.append(node("p", "方向　" + req.directions.join("、")));
    if (req.majors) ref.append(node("p", "适合专业　" + req.majors));
    if (req.skills.length) ref.append(node("p", "建议水平　" +
      req.skills.map(s => s.name + "（" + s.level + "）").join("、")));
    if (req.hours) ref.append(node("p", "常规练习量　每周 " + req.hours + " 小时"));
    ref.append(node("small", "以上为站内备赛建议，报名条件见赛事详情。"));
    box.append(ref);
  }
  box.append(sources(event));
  const next = node("div", "", "plan-next");
  const link = anchor("为这场比赛制订计划 →", "/plans?event=" + event.id);
  next.append(link);
  box.append(next);
  return box;
}

function policy(event) {
  const section = node("div");
  const text = event.benefits.trim();
  if (!text || text === "待补充") return node("span", "暂无校内依据");
  const lines = text.split("\n");
  const title = lines[0].match(/该竞赛为 (\w+) 类竞赛/);
  const sample = lines.find(line => line.includes("一等奖") && line.includes("加") && line.includes("分"));
  if (sample) section.append(node("p", "推免示例　" + sample));
  section.append(anchor(title ? title[1] + " 类 · 查全部分值" : "查看校内细则", "/events/" + event.id + "#benefits"));
  return section;
}

function comparison(rows) {
  const table = node("table");
  table.setAttribute("aria-label", "推荐赛事对比");
  const head = table.createTHead().insertRow();
  const titles = ["比赛","参赛形式","能力要求","组队情况","每周练习","保研与综测","适合程度"];
  for (const title of titles) {
    const th = node("th", title);
    th.scope = "col";
    head.append(th);
  }
  const body = table.createTBody();
  for (const item of rows) {
    const row = body.insertRow();
    const name = node("th");
    name.scope = "row";
    name.append(anchor(item.name, "/events/" + item.id), node("small", item.status));
    row.append(name);
    const values = [item.format || "待补充", item.skills, item.teamFit,
      item.hours + " 小时", policy(item), item.fit];
    values.forEach((value, i) => {
      const cell = row.insertCell();
      cell.dataset.label = titles[i+1];
      cell.append(value);
    });
  }
  return table;
}

function showResult() {
  const {ranking, summary, count, profile} = lastResult;
  const first = ranking[0];
  $("best-fit").textContent = "AI 智能选赛　/　" + first.fit;
  $("result-title").textContent = first.name;
  const meta = [first.edition, first.status, "建议每周练习 " + first.hours + " 小时"];
  $("best-meta").replaceChildren(...meta.map(value => node("span", value)));
  const recap = [profile.year, profile.major, profile.directions.join("、"), profile.team, "每周 " + profile.hours + " 小时"];
  $("input-recap").replaceChildren(...recap.map(value => node("span", value)));
  $("summary").textContent = summary;
  $("recommendation").replaceChildren(describe(first, true));
  $("scope").textContent = "已比较 " + count + " 场" + (count === ranking.length ? "" : "，展示入选的 " + ranking.length + " 场");
  $("comparison").replaceChildren(comparison(ranking));
  $("others").hidden = ranking.length < 2;
  $("more").replaceChildren(...ranking.slice(1).map(event => {
    const row = node("details", "", "alternative");
    const label = node("summary", event.name);
    label.append(node("small", event.fit));
    row.append(label, describe(event, false));
    return row;
  }));
  $("profile-view").hidden = true;
  $("result-view").hidden = false;
  document.title = "选赛结果 · " + first.name;
}

function view(scroll = true) {
  $("problem").hidden = true;
  $("report-body").hidden = false;
  const result = location.hash === "#result" && lastResult;
  if (result) showResult();
  else {
    $("profile-view").hidden = false;
    $("result-view").hidden = true;
    document.title = "AI 智能选赛 · 大学生智能选赛与备赛助手";
  }
  if (scroll) {
    $(result ? "result-title" : "form-title").focus({preventScroll:true});
    window.scrollTo(0, 0);
  }
}

function setBusy(value) {
  busy = value;
  for (const key of ["profile-fields","submit-profile","next-step","previous-step","clear","edit","again","retry"]) $(key).disabled = value;
  $("problem").hidden = true;
  $("progress").hidden = !value;
  $("report-body").hidden = value;
  form.setAttribute("aria-busy", String(value));
  if (value) $("feedback-area").scrollIntoView({block:"center"});
}

function errorMessage(message) {
  $("problem").querySelector("p").textContent = message;
  $("problem").hidden = false;
  $("feedback-area").focus({preventScroll:true});
  $("feedback-area").scrollIntoView({block:"center"});
}

async function analyze() {
  if (busy) return;
  if (!validateBefore(steps.length)) return;
  const profile = collect();
  remember();
  setBusy(true);
  let failure = "";
  try {
    const response = await fetch("/api/selection", {
      method: "POST", headers: {"Content-Type":"application/json"}, body:JSON.stringify(profile)
    });
    const data = await response.json();
    if (!response.ok) failure = data.error || "分析暂时失败，请重试。";
    else if (!data.ranking?.length) failure = "没有收到可用的推荐，请重试。";
    else lastResult = {...data, profile};
  } catch {
    failure = "未能连接本地服务，请检查连接后重试。";
  } finally {
    window.dispatchEvent(new Event("ai-finished"));
    setBusy(false);
  }
  if (failure) {
    if (!$("result-view").hidden) $("report-body").hidden = true;
    errorMessage(failure);
    return;
  }
  remember();
  if (location.hash !== "#result") history.pushState(null, "", "#result");
  view();
}

async function init() {
  $("problem").hidden = true;
  try {
    const response = await fetch("/api/selection/options");
    if (!response.ok) throw Error();
    options = await response.json();
    makeChoices();
  } catch {
    $("init").hidden = true;
    errorMessage("无法读取选赛表单，请检查本地服务后重试。");
    return;
  }
  ready = true;
  $("init").hidden = true;
  form.hidden = false;
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey));
    if (saved) {restore(saved.profile);lastResult = saved.result;
      if (Number.isInteger(saved.step) && steps[saved.step]) step = saved.step;
      if (lastResult?.ranking.some(e => !options.eventIds.includes(e.id))) {
        lastResult = null;
        remember();
      }}
    else {
      const old = JSON.parse(sessionStorage.getItem("contest-selection-v1"));
      if (old?.profile) restore(old.profile);
    }
  } catch { /* Start with an empty form. */ }
  updateSkills();
  checkMultiple();
  displayStep(step, false);
  view(false);
}

form.addEventListener("input", ({target}) => {
  if (target.dataset.skill) {
    ratings.set(target.dataset.skill, target.value);
    updateProgress();
  }
  if (target.name === "directions") {
    for (const el of form.querySelectorAll("[name=directions]")) {
      if (target.checked && el !== target && (target.value === options.explore || el.value === options.explore)) el.checked = false;
    }
    updateSkills();
  }
  if (target.name === "strengths" && target.checked) {
    for (const el of form.querySelectorAll("[name=strengths]")) {
      if (el !== target && (target.value === "还在探索" || el.value === "还在探索")) el.checked = false;
    }
  }
  checkMultiple();
  lastResult = null;
  remember();
});
form.addEventListener("submit", event => {
  event.preventDefault();
  if (step < steps.length - 1) goToStep(step + 1);
  else analyze();
});
$("edit").onclick = () => {
  displayStep(0, false);
  history.replaceState(null, "", location.pathname);
  view();
};
$("again").onclick = analyze;
$("retry").onclick = () => ready ? analyze() : init();
$("clear").onclick = () => {
  if (!confirm("清空本次填写和选赛结果？")) return;
  form.reset();
  displayStep(0, false);
  ratings.clear();
  updateSkills();
  lastResult = null;
  checkMultiple();
  remember();
  view();
};
window.addEventListener("popstate", () => {if (!busy) view();});
init();
