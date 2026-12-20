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
    throw Error("无法连接本机服务。请重新打开应用，再试一次。");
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
  return (total ? Math.floor(done * 100 / total) : 0) + "%";
}

function showLibrary(plans) {
  const finished = plans.filter(p => p.total && p.done === p.total).length;
  const empty = plans.filter(p => !p.total).length;
  $("stats").textContent = (plans.length - finished - empty) + " 份进行中　·　" + finished + " 份已完成" + (empty ? "　·　" + empty + " 份待添加任务" : "");
  for (const p of plans) {
    const a = el("a", "", "entry");
    a.href = "/plans?id=" + p.id;
    const title = el("div");
    title.append(el("p", p.edition + "　·　" + p.weeks + " 周　·　" + range(p.start,p.end), "muted"),
      el("h3",p.name), el("p",p.nextTask ? "接下来　" + p.nextTask : p.total ? "全部任务已完成" : "还没有任务，点击添加", "next"));
    const status = el("div","","list-progress");
    const progress = el("progress");
    progress.max = p.total || 1;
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
  if (!events.length) return problem("暂无在架赛事，请稍后更新目录。");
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

const aiInfo = $("generation-info").textContent;
function creatorMode() {
  const manual = $("manual").checked;
  $("generation-info").textContent = manual ? "仅在本机创建计划，不消耗 AI 次数。补充说明会作为备赛重点保存。" : aiInfo;
  $("generate").textContent = manual ? "创建空白计划 →" : "生成并保存计划 →";
}
form.oninput = ({target}) => {
  if (target.id === "manual") creatorMode();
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
  const data = {requestId, manual:$("manual").checked, title:$("plan-name").value.trim(), eventId:Number($("event").value), start:$("start").value, hours:budgets(),
    profile:!$("manual").checked && $("use-profile").checked && profile ? profile : null, notes:$("notes").value.trim()};
  $("problem").hidden = true;
  $("busy").textContent = data.manual ? "正在保存…" : "正在按周安排练习，完成后会自动保存。请保持页面打开…";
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
    if (!data.manual) window.dispatchEvent(new Event("ai-finished"));
    $("inputs").disabled = $("generate").disabled = false;
    $("busy").hidden = true;
    creatorMode();
  }
};

let selectedWeek = 0;
let allWeeks = false;

function showPlan(plan, message) {
  const opening = active?.id !== plan.id;
  active = plan;
  const weeks = plan.weeks;
  const today = iso(new Date());
  const current = weeks.findIndex(w => w.start <= today && today <= w.end);
  const first = weeks.findIndex(w => w.tasks.some(t => !t.done));
  const linked = weeks.findIndex(w => w.tasks.some(t => t.taskId === Number(params.get("task"))));
  if (opening) {
    allWeeks = false;
    selectedWeek = linked >= 0 ? linked : first >= 0 ? first : 0;
    if (linked < 0) {
      try {
        const saved = sessionStorage.getItem("week-" + plan.id);
        if (saved !== null && weeks[Number(saved)]) selectedWeek = Number(saved);
      } catch { /* Use the first unfinished week. */ }
    }
  }
  selectedWeek = Math.min(selectedWeek, weeks.length - 1);
  $("week-list").replaceChildren(...weeks.map((w,i) => {
    const button = el("button");
    button.type = "button";
    button.setAttribute("aria-controls", "week-" + i);
    button.append(el("strong", "第 " + (i+1) + " 周" + (i === current ? " · 本周" : "")),
      el("small"), el("span", range(w.start,w.end)), el("progress"));
    button.onclick = () => {
      selectWeek(i);
      if ($("weeks").getBoundingClientRect().top < 0) $("week-layout").scrollIntoView();
    };
    return button;
  }));
  $("week-select").replaceChildren(...weeks.map((w,i) => new Option("",i)));
  $("title").textContent = plan.title || plan.name;
  $("event-link").hidden = !!plan.withdrawn;
  $("offline-event").hidden = !plan.withdrawn;
  document.title = (plan.title || plan.name) + " · 我的备赛";
  $("event-link").href = "/events/" + plan.eventId;
  $("plan-meta").textContent = (plan.title ? plan.name + " · " : "") + plan.edition + (plan.closed ? "　·　往届备赛参考" : "");
  $("plan-range").textContent = range(weeks[0].start,weeks.at(-1).end) + "　·　" + weeks.length + " 周计划";
  $("strategy").textContent = plan.strategy;
  $("weeks").replaceChildren(...weeks.map((w,i) => {
    const row = el("details","","week");
    row.id = "week-" + i;
    row.open = allWeeks || i === selectedWeek;
    const header = el("summary");
    const title = el("div");
    const mins = w.tasks.reduce((total,t)=>total+t.minutes,0);
    const timing = el("p", "", "timing muted");
    timing.append(el("span",range(w.start,w.end)));
    if (w.tasks.length) timing.append(el("span","练习 " + duration(mins) + " / 可用 " + duration(w.budgetMinutes)));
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
      if (t.tip) text.append(el("span","练习建议　" + t.tip, "tip"));
      label.append(box,text,el("span",duration(t.minutes),"duration"));
      const line = el("div","","task-line");
      const practice = el("a","开始训练 →","practice-link");
      practice.onclick = event => { if (saving) event.preventDefault(); };
      practice.href = "/practice?plan=" + plan.id + "&task=" + t.taskId;
      practice.setAttribute("aria-label","开始训练，" + t.action);
      const controls = el("div","","manage-actions");
      if (!plan.withdrawn) controls.append(practice);
      for (const [op,name] of [["edit","编辑"],["remove","删除"]]) {
        const button = el("button",name,op === "edit" ? "plain" : "plain danger");
        button.setAttribute("aria-label",name + "任务，" + t.action);
        button.onclick = () => openEditor(op,i,t);
        controls.append(button);
      }
      line.append(label, controls);
      tasks.append(line);
    });
    const add = el("button","＋ 添加任务","add-task");
    add.onclick = () => openEditor("add",i);
    tasks.append(add);
    row.append(tasks);
    row.ontoggle = expandLabel;
    return row;
  }));
  $("detail").hidden = false;
  selectWeek(selectedWeek, allWeeks);
  updateProgress(message);
  if (opening && params.has("task")) {
    const task = Number(params.get("task"));
    const link = Array.from($("weeks").querySelectorAll(".practice-link")).find(a => a.href.endsWith("&task="+task));
    link?.scrollIntoView({block:"center"});
  }
  expandLabel();
}

function selectWeek(index, showAll = false) {
  selectedWeek = index;
  allWeeks = showAll;
  $("week-select").value = String(index);
  $("week-picker").hidden = allWeeks || active.weeks.length === 1;
  $("single-week").hidden = !allWeeks;
  $("expand").hidden = active.weeks.length === 1;
  for (const [i, row] of [...$("weeks").children].entries()) {
    row.hidden = !allWeeks && i !== index;
    if (!allWeeks) row.open = i === index;
    $("week-list").children[i].setAttribute("aria-pressed", String(i === index));
  }
  if (!showAll) {
    try { sessionStorage.setItem("week-" + active.id, String(index)); } catch { /* Optional. */ }
    if (params.has("task") && !active.weeks[index].tasks.some(t => t.taskId === Number(params.get("task")))) {
      params.delete("task");
      history.replaceState(null,"","/plans?id=" + active.id);
    }
  }
  expandLabel();
}
$("week-select").onchange = () => {
  selectWeek(Number($("week-select").value));
  if ($("week-layout").getBoundingClientRect().top < 0) $("week-layout").scrollIntoView();
};
$("single-week").onclick = () => selectWeek(selectedWeek);

function expandLabel() {
  $("expand").textContent = $("weeks").querySelector("details:not([open])") ? "全部展开" : "全部收起";
}
$("expand").onclick = () => {
  const open = !allWeeks || !!$("weeks").querySelector("details:not([open])");
  if (!allWeeks) selectWeek(selectedWeek, true);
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
    row.querySelector(".week-count").textContent = !w.tasks.length ? "无任务" : count === w.tasks.length ? "✓ 已完成" : count + " / " + w.tasks.length + " 项";
    const button = $("week-list").children[i];
    const status = row.querySelector(".week-count").textContent;
    button.querySelector("small").textContent = status;
    const progress = button.querySelector("progress");
    progress.max = w.tasks.length || 1;
    progress.value = count;
    progress.setAttribute("aria-label", "第 " + (i+1) + " 周完成进度");
    $("week-select").options[i].textContent = button.querySelector("strong").textContent + "　" + status;
    row.querySelectorAll("input").forEach((input,j) => {input.checked = w.tasks[j].done;});
  });
  $("change-plan").disabled = done === total || !!active.withdrawn;
  $("restore-plan").hidden = !active.canRestore;
  $("change-hint").textContent = active.withdrawn ? "赛事已下架，保留本机计划和打卡。" : !total ? "先添加一项任务，再调整计划。" : done === total ? "所有任务已完成" : "仅重排未完成任务，预览后再保存。";
  $("overall").max = total || 1;
  $("overall").value = done;
  $("percent").textContent = percent(done,total);
  $("count").textContent = total ? "已完成 " + done + " / " + total + " 项" : "等待添加任务";
  $("save-state").textContent = !total ? "选择周次，添加你的第一项任务。" : message;
}

$("weeks").onchange = async ({target}) => {
  if (saving || target.type !== "checkbox") return;
  const update = {revision:active.revision, week:Number(target.dataset.week), task:Number(target.dataset.task), done:target.checked};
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

let preview, changing = false;
const allTasks = plan => plan.weeks.flatMap(w => w.tasks);
const remaining = week => week.tasks.filter(t => !t.done);
const minutesOf = tasks => tasks.reduce((sum,t) => sum + t.minutes, 0);

function adjustmentTop() {
  $("change-title").focus({preventScroll:true});
  window.scrollTo(0,0);
}

function editTime() {
  preview = null;
  $("change-title").textContent = "AI 调整计划";
  $("change-info").textContent = "告诉我接下来能投入多少时间，哪些练习需要优先安排。";
  $("comparison").hidden = $("change-error").hidden = true;
  $("change-form").hidden = false;
  adjustmentTop();
}

function adjustLimits() {
  const today = iso(new Date());
  const weeks = [...active.weeks];
  const overdue = weeks.filter(w=>w.end < today).flatMap(remaining).length;
  const expired = weeks.at(-1).end < today;
  if (expired) {
    const end = new Date(today + "T12:00:00");
    end.setDate(end.getDate()+6);
    weeks.push({start:today, end:iso(end), tasks:[], budgetMinutes:240});
  }
  $("limits").replaceChildren(...weeks.map((week,i) => {
    const past = week.end < today;
    const spent = minutesOf(week.tasks.filter(t => t.done));
    const label = el("label");
    const caption = el("span", "第 " + (i+1) + " 周" + (week.start<=today && !past ? " · 本周" : ""));
    caption.append(el("small",range(week.start,week.end)));
    const input = el("input");
    Object.assign(input,{type:"number", min:"0", max:String(Math.floor((10080-spent)*100/60)/100),
      step:"any", inputMode:"decimal", required:true, disabled:past,
      value:past ? "0" : String(Math.round((week.budgetMinutes-spent)*100/60)/100)});
    input.setAttribute("aria-label","第 "+(i+1)+" 周剩余小时数");
    label.append(caption,el("span",past ? "已结束" : remaining(week).length+" 项待办","muted"),input,el("span","小时"));
    return label;
  }));
  $("late-note").textContent = (overdue ? "已过期的 " + overdue + " 项待办会一起补排。" : "") +
    (expired ? "原计划已结束，本次增加一周补练，可在确认前查看。" : "时间按分钟计算，允许填写小数。");
  displayTotal();
}

function availableMinutes() {
  return Array.from($("limits").querySelectorAll("input"), input => Math.round(Number(input.value)*60));
}
function displayTotal() {
  const total = availableMinutes().reduce((sum,x)=>sum+x,0);
  $("capacity").textContent = total > 0 ? "剩余可用时间合计　" + duration(total) : "请至少为一周安排时间。";
}
$("limits").oninput = displayTotal;

function setChanging(value, text="") {
  changing = value;
  $("change-loading").textContent = text;
  $("change-loading").hidden = !value;
  for (const id of ["change-fields","preview-plan","confirm-plan","back-plan","revise","discard"]) $(id).disabled = value;
  if (value) {
    $("change-error").hidden = true;
    $("change-loading").scrollIntoView({block:"nearest"});
  }
}

function openAdjustment(restore) {
  if (saving || changing) return;
  $("problem").hidden = $("detail").hidden = $("comparison").hidden = $("change-error").hidden = true;
  $("adjustment").hidden = false;
  $("change-event").textContent = active.title || active.name;
  const tasks = allTasks(active);
  const count = tasks.filter(t => t.done).length;
  $("progress-note").textContent = "已打卡 " + count + " 项　·　待办 " + (tasks.length - count) + " 项";
  if (restore) {
    $("change-form").hidden = true;
    $("change-title").textContent = "恢复上一版本";
    $("change-info").textContent = "核对上一版的安排，确认后再恢复。";
    adjustmentTop();
    getPreview(true);
  } else {
    $("change-notes").value = "";
    adjustLimits();
    editTime();
  }
}

function returnToDetail() {
  if (changing) return;
  preview = null;
  $("adjustment").hidden = true;
  $("detail").hidden = false;
  $("title").focus({preventScroll:true});
  window.scrollTo(0,0);
}

function changeError(err) {
  $("change-error").querySelector("p").textContent = err.message;
  $("change-error").hidden = false;
  $("change-error").scrollIntoView({block:"center"});
}

async function getPreview(restore) {
  if (changing) return;
  const request = {revision:active.revision};
  if (!restore) Object.assign(request,{notes:$("change-notes").value.trim(), minutes:availableMinutes()});
  setChanging(true, restore ? "正在读取本地上一版本…" : "AI 正在核对打卡进度、重新安排任务，原计划保持不变…");
  try {
    preview = await api("/" + active.id + (restore ? "/restore" : "/preview"),"POST",request);
    showComparison(preview.draft);
  } catch (error) {
    changeError(error);
  } finally {
    if (!restore) window.dispatchEvent(new Event("ai-finished"));
    setChanging(false);
  }
}

$("change-form").onsubmit = event => { event.preventDefault(); getPreview(false); };
$("change-plan").onclick = () => openAdjustment(false);
$("restore-plan").onclick = () => openAdjustment(true);
$("revise").onclick = editTime;
$("back-plan").onclick = $("discard").onclick = returnToDetail;
$("reload-plan").onclick = () => location.reload();

function byTask(plan) {
  return new Map(plan.weeks.flatMap((w,i)=>w.tasks.map(t=>[t.taskId,{week:i, minutes:t.minutes}])));
}

function side(week,i,title,other,after) {
  const box = el("div","",after ? "side proposed" : "side");
  const head = el("div","","side-head");
  head.append(el("strong",title), el("span",week ? duration(minutesOf(remaining(week))) : "—"));
  box.append(head);
  if (!week) {
    box.append(el("p","此版本没有这一周。","muted"));
    return box;
  }
  box.append(el("p",week.focus,"focus"));
  const tasks = el("ul");
  for (const t of week.tasks) {
    const pair = other.get(t.taskId);
    const li = el("li","",t.done ? "locked" : "");
    const info = [];
    if (t.done) info.push("✓ 已打卡");
    if (pair.week !== i) info.push((after ? "来自" : "移至") + "第 " + (pair.week+1) + " 周");
    if (after && t.minutes !== pair.minutes) info.push(duration(pair.minutes) + " → " + duration(t.minutes));
    else info.push(duration(t.minutes));
    li.append(el("p",t.action),el("small",info.join("　")));
    if (t.tip && !t.done) li.append(el("p",t.tip,"muted"));
    tasks.append(li);
  }
  if (week.tasks.length) box.append(tasks,el("p","成果　" + week.output,"muted"));
  else box.append(el("p","不安排练习。","muted"));
  return box;
}

function showComparison({plan,reason,restore}) {
  const before = byTask(active), after = byTask(plan);
  const moved = Array.from(before).filter(([id,t])=>t.week !== after.get(id).week).length;
  const revised = Array.from(before).filter(([id,t])=>t.minutes !== after.get(id).minutes).length;
  $("change-form").hidden = true;
  $("comparison").hidden = false;
  $("change-title").textContent = restore ? "恢复前后对比" : "调整前后对比";
  $("change-info").textContent = moved + " 项换周，" + revised + " 项时长变化。下方每周合计只计算待办时间。";
  $("why-title").textContent = restore ? "恢复说明" : "调整原因";
  $("why").textContent = reason;
  $("revise").hidden = restore;
  $("confirm-plan").textContent = restore ? "确认恢复" : "确认保存";
  $("confirm-hint").textContent = restore ? "恢复后将用掉此次回退机会，最新打卡状态不变。" :
    "尚未保存。确认后保留一个可恢复的上一版本。";
  const next = restore ? "恢复后" : "调整后";
  const summary = el("div","","pair comparison-summary");
  for (const [caption,version] of [["当前重点",active],[next+"的重点",plan]]) {
    const col = el("div");
    col.append(el("strong",caption),el("p",version.strategy));
    summary.append(col);
  }
  const container = $("compare-weeks");
  container.replaceChildren(summary);
  for (let i=0;i<Math.max(active.weeks.length,plan.weeks.length);i++) {
    const old = active.weeks[i], proposed = plan.weeks[i], week = old || proposed;
    const row = el("details","","compare-week");
    const header = el("summary");
    const prior = old ? minutesOf(remaining(old)) : 0;
    const following = proposed ? minutesOf(remaining(proposed)) : 0;
    header.append(el("strong","第 " + (i+1) + " 周"),el("span",range(week.start,week.end),"muted"),
      el("span",duration(prior) + " → " + duration(following),"delta"));
    const columns = el("div","","pair");
    columns.append(side(old,i,"当前安排",after,false),side(proposed,i,next,before,true));
    row.open = !!(prior || following || !old || !proposed);
    row.append(header,columns);
    container.append(row);
  }
  adjustmentTop();
}

$("confirm-plan").onclick = async () => {
  if (changing || !preview) return;
  const restore = preview.draft.restore;
  setChanging(true, "正在保存到本机…");
  try {
    const saved = await api("/"+active.id+"/confirm", "POST", preview);
    returnToSaved(saved, restore);
  } catch (error) {
    changeError(error);
  } finally {
    setChanging(false);
  }
};

function returnToSaved(saved, restore) {
  preview = null;
  $("adjustment").hidden = true;
  showPlan(saved, restore ? "已恢复上一版本，最新打卡记录已保留。" : "新安排已保存，打卡记录已保留。");
  window.scrollTo(0,0);
  $("title").focus({preventScroll:true});
}


const editor = $("editor");
$("rename").onclick = () => openEditor("rename");
$("delete-plan").onclick = () => openEditor("delete");
$("close-editor").onclick = () => editor.close();
editor.oncancel = event => { if (saving) event.preventDefault(); };

function openEditor(op, index, task) {
  if (saving) return;
  const week = active.weeks[index];
  const deleting = op === "delete" || op === "remove";
  const fields = $("task-fields");
  const button = $("save-edit");
  const title = active.title || active.name;
  $("edit-context").textContent = week ? "第 " + (index+1) + " 周 · " + week.focus : active.edition;
  $("edit-heading").textContent = {rename:"修改计划名称",add:"添加任务",edit:"编辑任务",remove:"删除这项任务？",delete:"删除这份计划？"}[op];
  $("title-field").hidden = $("edit-name").disabled = op !== "rename";
  $("edit-name").value = title.slice(0,60);
  fields.hidden = fields.disabled = deleting || op === "rename";
  $("edit-action").value = task?.action || "";
  $("edit-check").value = task?.check || "";
  $("edit-minutes").value = task?.minutes || 30;
  $("edit-error").textContent = "";
  button.textContent = deleting ? "确认删除" : "保存";
  button.classList.toggle("destructive",deleting);
  const note = $("edit-note");
  note.textContent = {
    delete:"将删除「" + title + "」及其所有任务、打卡和上一版本。已生成的练习和作答仍在训练记录中。删除后无法恢复。",
    remove:"将删除「" + (task?.action || "") + "」和对应打卡，上一版本也会同步删除这项任务。已生成的练习和作答会保留。",
    rename:"仅修改计划名称，关联赛事和学习进度不变。"
  }[op] || "";
  if (!fields.hidden) {
    const other = minutesOf(week.tasks.filter(t => t.taskId !== task?.taskId));
    const explain = () => {
      const sum = other + Number($("edit-minutes").value);
      note.textContent = sum > week.budgetMinutes ?
        "保存后本周可用时间将从 " + duration(week.budgetMinutes) + " 增至 " + duration(sum) + "。" :
        "本周合计 " + duration(sum) + "，可用 " + duration(week.budgetMinutes) + "。";
      if (task?.done) note.textContent += " 本次修改会保留打卡。";
    };
    $("edit-minutes").oninput = explain;
    explain();
  }
  $("edit-form").onsubmit = async event => {
    event.preventDefault();
    if (saving) return;
    const payload = {op,revision:active.revision,taskId:task?.taskId,week:index,
      title:$("edit-name").value,action:$("edit-action").value,check:$("edit-check").value,
      minutes:Number($("edit-minutes").value)};
    const expanded = [...$("weeks").children].map(w=>w.open);
    const caption = button.textContent;
    saving = $("edit-fields").disabled = true;
    button.textContent = "处理中…";
    try {
      const plan = await api("/"+active.id,"POST",payload);
      if (plan.deleted) {
        sessionStorage.setItem("removed-plan","1");
        location.replace("/plans");
        return;
      }
      editor.close();
      if (params.has("task")) {
        params.delete("task");
        history.replaceState(null,"","/plans?id="+plan.id);
      }
      showPlan(plan, {add:"任务已添加。",edit:"任务已更新。",remove:"任务已删除，训练记录已保留。",rename:"计划名称已保存。"}[op]);
      if (allWeeks) [...$("weeks").children].forEach((row,i)=>{row.open=expanded[i];});
      if (week) $("weeks").children[index].querySelector(".add-task").focus({preventScroll:true});
    } catch (err) {
      $("edit-error").textContent = err.message;
    } finally {
      saving = $("edit-fields").disabled = false;
      button.textContent = caption;
    }
  };
  editor.showModal();
  $(deleting ? "close-editor" : fields.hidden ? "edit-name" : "edit-action").focus();
}
if (sessionStorage.getItem("removed-plan")) {
  sessionStorage.removeItem("removed-plan");
  const msg = el("p","计划已删除，相关练习仍可在模拟训练中查看。","notice");
  msg.setAttribute("role","status");
  $("overview").before(msg);
}
