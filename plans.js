"use strict";
const $ = id => document.getElementById(id);
const form = $("create-form");
const params = new URLSearchParams(location.search);
let profile, events, active, requestId;
let saving = false;

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

async function api(path, method = "GET", body) {
  let response, json;
  try {
    response = await fetch("/api/plans" + path, {
      method, headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)
    });
    json = await response.json();
  } catch {
    throw Error("无法连接本机服务。请检查网站是否还在运行，再试一次。");
  }
  if (!response.ok) throw Error(json.error || "请求失败，请重试。");
  return json;
}

function problem(message) {
  $("problem").querySelector("p").textContent = message;
  $("problem").hidden = false;
  $("problem").scrollIntoView({block:"nearest"});
}

function iso(d) {
  return [String(d.getFullYear()).padStart(4,"0"), ...[d.getMonth()+1,d.getDate()].map(n => String(n).padStart(2,"0"))].join("-");
}

function range(start, end) {
  const left = start.replaceAll("-", ".");
  return left + " — " + (start.slice(0,4) === end.slice(0,4) ? end.slice(5) : end).replaceAll("-", ".");
}

function duration(mins) {
  if (mins < 60) return mins + " 分钟";
  return Math.floor(mins/60) + " 小时" + (mins % 60 ? " " + mins%60 + " 分钟" : "");
}

function percent(done,total) {
  return Math.floor(done * 100 / total) + "%";
}

function showLibrary(plans) {
  const finished = plans.filter(p => p.done === p.total).length;
  $("stats").textContent = (plans.length - finished) + " 份进行中　·　" + finished + " 份已完成";
  for (const p of plans) {
    const a = el("a", "", "entry");
    a.href = "/plans?id=" + p.id;
    const title = el("div");
    title.append(el("p", p.edition + "　·　" + p.weeks + " 周　·　" + range(p.start,p.end), "muted"),
      el("h3",p.name), el("p",p.nextTask ? "接下来　" + p.nextTask : "全部任务已完成", "next"));
    const status = el("div","","list-progress");
    const progress = el("progress");
    progress.max = p.total;
    progress.value = p.done;
    progress.setAttribute("aria-label","任务进度");
    status.append(el("strong",percent(p.done,p.total)), el("span",p.done + " / " + p.total + " 项"), progress);
    a.append(title, status, el("span","→","arrow"));
    $("plan-list").append(a);
  }
  $("overview").hidden = false;
}

function initCreator(plans) {
  $("cancel").hidden = !plans.length;
  if (!events.length) return problem("赛事目录为空，请先在赛事管理中添加比赛。");
  const saved = (() => {
    try { return JSON.parse(sessionStorage.getItem("contest-selection-v2")); }
    catch { return null; }
  })();
  profile = saved?.result?.profile;
  if (profile) {
    $("profile-summary").textContent = [profile.year, profile.major, profile.team, profile.experience,
      ...profile.goals, "每周 " + profile.hours + " 小时"].join(" · ");
    $("inherited").hidden = false;
    $("back-select").textContent = "查看或修改选赛信息 →";
    $("back-select").href = "/select#result";
  }
  for (const e of events) $("event").add(new Option(e.name + " · " + e.edition, e.id));
  const selected = Number(params.get("event") || saved?.result?.ranking[0]?.id);
  if (selected && events.some(e => e.id === selected)) $("event").value = String(selected);
  else if (params.has("event")) return problem("找不到所选比赛，请重新选择。");
  $("start").value = iso(new Date());
  $("creator").hidden = false;
  document.title = "新建计划 · 我的备赛";
  setupEvent();
  buildHours();
}

function setupEvent() {
  const e = events.find(event => event.id === Number($("event").value));
  $("edition").textContent = e.status + (e.closed ? "，使用往届资料练习，计划日期由你自己安排。" : "");
  if (!$("hours").dataset.edited) {
    $("hours").value = (profile && $("use-profile").checked ? profile.hours : e.hours) || 4;
  }
}

function cycle() {
  const val = form.elements.period.value;
  return val === "custom" ? ($("custom").validity.valid ? Number($("custom").value) : 0) : Number(val);
}

function buildHours() {
  const custom = form.elements.period.value === "custom";
  $("custom-row").hidden = $("custom").disabled = !custom;
  const container = $("week-hours");
  const old = Array.from(container.querySelectorAll("input"), input => input.value);
  container.replaceChildren();
  for (let i=0; i<cycle(); i++) {
    const label = el("label","第 " + (i+1) + " 周");
    const input = el("input");
    Object.assign(input, {type:"number", min:"0.5", max:"168", step:"0.5", inputMode:"decimal", value:old[i] || ""});
    label.append(input);
    container.append(label);
  }
  showRange();
}

function budgets() {
  return Array.from($("week-hours").querySelectorAll("input"), i => Number(i.value || $("hours").value));
}

function showRange() {
  for (const input of $("week-hours").querySelectorAll("input")) input.placeholder = $("hours").value + " 小时";
  const start = $("start").value;
  if (!start || !cycle() || !form.checkValidity()) {
    $("range").textContent = "";
    return;
  }
  const end = new Date(start + "T12:00:00");
  end.setDate(end.getDate()+cycle()*7-1);
  $("range").textContent = range(start,iso(end)) + "　·　共可投入 " + budgets().reduce((a,b)=>a+b,0) + " 小时";
}

form.oninput = ({target}) => {
  requestId = null;
  if (target.id === "hours") target.dataset.edited = "yes";
  if (target.id === "event" || target.id === "use-profile") setupEvent();
  if (target.name === "period" || target.id === "custom") buildHours();
  else showRange();
};
$("week-hours").addEventListener("invalid", () => { $("adjust").open = true; }, true);

form.onsubmit = async ev => {
  ev.preventDefault();
  if ($("inputs").disabled) return;
  requestId ||= crypto.randomUUID().replaceAll("-","");
  const data = {requestId, eventId:Number($("event").value), start:$("start").value, hours:budgets(),
    profile:$("use-profile").checked && profile ? profile : null, notes:$("notes").value.trim()};
  $("problem").hidden = true;
  $("busy").hidden = false;
  $("inputs").disabled = $("generate").disabled = true;
  $("generate").textContent = "正在生成…";
  try {
    const plan = await api("", "POST", data);
    history.replaceState(null,"","/plans?id=" + plan.id);
    $("creator").hidden = true;
    showPlan(plan, "计划已保存到本机。勾选任务即可打卡，再次点击可撤销。");
    window.scrollTo(0,0);
    $("title").focus({preventScroll:true});
  } catch (error) {
    problem(error.message);
  } finally {
    $("inputs").disabled = $("generate").disabled = false;
    $("busy").hidden = true;
    $("generate").textContent = "生成并保存计划 →";
  }
};

function showPlan(plan, message) {
  active = plan;
  const weeks = plan.weeks;
  const today = iso(new Date());
  const current = weeks.findIndex(w => w.start <= today && today <= w.end);
  const first = weeks.findIndex(w => w.tasks.some(t => !t.done));
  $("title").textContent = plan.name;
  document.title = plan.name + " · 我的备赛";
  $("event-link").href = "/events/" + plan.eventId;
  $("plan-meta").textContent = plan.edition + (plan.closed ? "　·　往届备赛参考" : "");
  $("plan-range").textContent = range(weeks[0].start,weeks.at(-1).end) + "　·　" + weeks.length + " 周计划";
  $("strategy").textContent = plan.strategy;
  $("weeks").replaceChildren(...weeks.map((w,i) => {
    const row = el("details","","week");
    row.open = i === (first === -1 ? 0 : first);
    const header = el("summary");
    const title = el("div");
    const mins = w.tasks.reduce((total,t)=>total+t.minutes,0);
    const timing = el("p", "", "timing muted");
    timing.append(el("span",range(w.start,w.end)), el("span","练习 " + duration(mins) + " / 可用 " + duration(w.budgetMinutes)));
    title.append(el("strong",w.focus), timing);
    const num = el("span","第 " + (i+1) + " 周","week-no");
    if (i === current) num.append(el("small","本周"));
    header.append(num,title,el("span","","week-count"));
    row.append(header);
    const tasks = el("div","","tasks");
    tasks.append(el("p","本周成果　" + w.output, "output"));
    w.tasks.forEach((t,j) => {
      const label = el("label","","task");
      const box = el("input");
      box.type = "checkbox";
      box.dataset.week = i;
      box.dataset.task = j;
      const text = el("span");
      text.append(el("strong",t.action), el("span","完成标准　" + t.check,"muted"));
      label.append(box,text,el("span",duration(t.minutes),"duration"));
      tasks.append(label);
    });
    row.append(tasks);
    row.ontoggle = expandLabel;
    return row;
  }));
  $("detail").hidden = false;
  updateProgress(message);
  expandLabel();
}

function expandLabel() {
  $("expand").textContent = $("weeks").querySelector("details:not([open])") ? "全部展开" : "全部收起";
}
$("expand").onclick = () => {
  const open = !!$("weeks").querySelector("details:not([open])");
  for (const week of $("weeks").children) week.open = open;
  expandLabel();
};

function updateProgress(message) {
  let total = 0, done = 0;
  active.weeks.forEach((w,i) => {
    const row = $("weeks").children[i];
    const count = w.tasks.filter(t=>t.done).length;
    done += count;
    total += w.tasks.length;
    row.querySelector(".week-count").textContent = count === w.tasks.length ? "✓ 已完成" : count + " / " + w.tasks.length + " 项";
    row.querySelectorAll("input").forEach((input,j) => {input.checked = w.tasks[j].done;});
  });
  $("overall").max = total;
  $("overall").value = done;
  $("percent").textContent = percent(done,total);
  $("count").textContent = "已完成 " + done + " / " + total + " 项";
  $("save-state").textContent = done === total ? "全部任务已完成，打卡记录已保存。" : message;
}

$("weeks").onchange = async ({target}) => {
  if (saving || target.type !== "checkbox") return;
  const update = {week:Number(target.dataset.week), task:Number(target.dataset.task), done:target.checked};
  saving = true;
  $("problem").hidden = true;
  const boxes = $("weeks").querySelectorAll("input");
  boxes.forEach(b=>{b.disabled=true;});
  $("save-state").textContent = "正在保存…";
  try {
    active = await api("/" + active.id, "PUT", update);
    updateProgress(update.done ? "已打卡，进度已保存。" : "已撤销打卡，进度已保存。");
  } catch(error) {
    updateProgress("未确认保存，请刷新后检查。");
    problem(error.message);
  } finally {
    boxes.forEach(b=>{b.disabled=false;});
    saving = false;
  }
};

async function init() {
  try {
    if (params.has("id")) {
      const id = params.get("id");
      if (!/^[1-9][0-9]*$/.test(id)) throw Error("无效的计划编号。");
      showPlan(await api("/" + id), "勾选任务即可打卡，进度自动保存到本机。");
    } else {
      const data = await api("");
      events = data.events;
      if (params.has("event") || params.has("new") || !data.plans.length) initCreator(data.plans);
      else showLibrary(data.plans);
    }
  } catch(error) {
    problem(error.message);
  } finally {
    $("loading").hidden = true;
  }
}
window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
init();
