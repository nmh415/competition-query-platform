"use strict";
const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
let current, plan, task, records, events;
let pending = false, request;
const stamp = value => value.slice(0,16).replace("T"," ");

function element(tag, text, cls) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

async function api(path, body, method="POST") {
  let response, data;
  try {
    response = await fetch("/api/" + path, body ? {
      method, headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)
    } : {});
    data = await response.json();
  } catch {
    throw Error("无法连接本机服务。请重新打开应用后再试。");
  }
  if (!response.ok) throw Error(data.error || "请求失败，请重试。");
  return data;
}

function error(err) {
  $("problem").hidden = false;
  $("problem").querySelector("p").textContent = err.message;
  $("problem").scrollIntoView({block:"nearest"});
}

function planLinks(planId, taskId) {
  $("back").href = "/plans?id=" + planId + "&task=" + taskId;
  $("back").textContent = "← 返回备赛任务";
  $("again").href = "/practice?plan=" + planId + "&task=" + taskId;
}

function showHistory() {
  const planId = current?.planId || plan?.id;
  const taskId = current?.taskId || task?.taskId;
  $("filter-wrap").hidden = !planId;
  const rows = planId && $("filter").checked ?
    records.filter(r => r.plan_id === planId && r.task_id === taskId) : records;
  $("count").textContent = rows.length + " 道";
  $("empty").textContent = rows.length ? "" : "生成的题目会保存在这里，随时可以回来继续作答。";
  $("records").replaceChildren(...rows.map(r => {
    const a = element("a","");
    a.href = "/practice?id=" + r.id;
    if (r.id === current?.id) a.setAttribute("aria-current","page");
    const event = events.find(e => e.id === r.event_id);
    a.append(element("small", event?.abbr || event?.name || "模拟训练"),
      element("strong",r.title),element("small", stamp(r.updated) + (r.attempts ? " · 已答 " + r.attempts + " 次" : " · 待作答")));
    return a;
  }));
}
$("filter").onchange = showHistory;

function setup() {
  if (!events.length || (plan && plan.withdrawn)) {
    $("intro").textContent = "暂无可选赛事，仍可查看和订正已有练习。";
    return;
  }
  $("setup").hidden = false;
  $("chooser").hidden = !!task;
  $("event").disabled = !!task;
  for (const e of events) $("event").add(new Option(e.name + " · " + e.edition, e.id));
  if (task) {
    planLinks(plan.id, task.taskId);
    $("context").textContent = plan.name + "　/　第 " + task.week + " 周";
    $("intro").textContent = task.focus === task.action ? "按这项任务的完成标准出题，答完可以修改重练。" : task.focus;
    $("task-info").hidden = false;
    $("action").textContent = task.action;
    $("check").textContent = "完成标准　" + task.check;
    $("notes").placeholder = "例如，想把上次容易做错的步骤单独练一遍。";
  } else if (params.has("event")) {
    if (events.some(e => e.id === Number(params.get("event")))) $("event").value = params.get("event");
    else error(Error("该赛事已下架，请选择其他比赛。"));
  }
}

function showAttempts() {
  const list = current.attempts;
  $("attempt-log").hidden = !list.length;
  $("attempts").replaceChildren(...list.map((a,i) => {
    const row = element("details","");
    row.append(element("summary", "第 " + (list.length-i) + " 次　" + a.review.level + "　·　" + stamp(a.created)));
    for (const [label, value] of [["作答",a.answer],["评价",a.review.feedback],["错误分析",a.review.analysis],
      ["参考解法",a.review.reference],["练习建议",a.review.next]]) {
      row.append(element("h3",label),element("p",value,"copy"));
    }
    const remove = element("button","删除本次作答","plain danger");
    remove.type = "button";
    remove.onclick = () => requestRemoval(a);
    row.append(remove);
    return row;
  }));
}

$("to-question").onclick = () => $("exercise").scrollIntoView();
$("to-answer").onclick = () => document.querySelector(".answer-pane").scrollIntoView();

const reviews = [...document.querySelectorAll(".review-choices button")];
function switchReview(section) {
  for (const button of reviews) {
    const id = button.getAttribute("aria-controls");
    button.setAttribute("aria-pressed", String(id === section));
    $(id).hidden = id !== section;
  }
  $("result").hidden = section === "submit-answer";
}
for (const button of reviews) button.onclick = () => switchReview(button.getAttribute("aria-controls"));
$("history-open").onclick = () => $("history-dialog").showModal();
$("history-close").onclick = () => $("history-dialog").close();

function showExercise(data) {
  $("studio").classList.add("solving");
  $("history-link").hidden = true;
  $("history-open").hidden = false;
  $("history-dialog").append($("history"));
  $("removed-attempt").hidden = true;
  current = data;
  $("setup").hidden = true;
  $("exercise").hidden = false;
  $("context").replaceChildren(document.createTextNode(data.name + "　/　"),element("span",data.edition));
  $("intro").textContent = data.task ? "出题任务　" + data.task.action : (data.notes || "自由练习");
  if (data.planId) planLinks(data.planId, data.taskId);
  else $("again").href = "/practice?event=" + data.eventId;
  const ex = data.exercise;
  $("meta").replaceChildren(element("span",data.difficulty),element("span",ex.skill),element("span","约 " + ex.minutes + " 分钟"));
  $("topic").textContent = ex.title;
  document.title = ex.title + " · AI 模拟训练";
  $("question").textContent = ex.question;
  $("criteria").textContent = ex.criteria;
  const latest = data.attempts[0];
  $("skip").href = $("again").href;
  const offline = !events.some(e => e.id === data.eventId);
  $("skip").hidden = !!latest || offline;
  $("again").hidden = offline;
  if (data.detached) $("intro").textContent += "（原任务已删除）";
  $("answer").value = latest?.answer || "";
  count();
  $("answer").readOnly = !!latest;
  $("answer-area").querySelector("button").hidden = !!latest;
  $("answer-area").querySelector(".fine").hidden = !!latest;
  $("attempt-log").open = false;
  $("to-answer").textContent = latest ? "作答与评价 ↓" : "去作答 ↓";
  $("review-actions").hidden = document.querySelector(".review-choices").hidden = !latest;
  switchReview(latest ? "review-summary" : "submit-answer");
  if (latest) {
    $("saved").textContent = "第 " + data.attempts.length + " 次 · 已保存";
    $("verdict").textContent = "AI 评价 · " + latest.review.level;
    for (const key of ["feedback","analysis","reference","next"]) $(key).textContent = latest.review[key];
  }
  showAttempts();
  showHistory();
}

function count() {
  $("length").textContent = $("answer").value.length + " / 6000";
}
$("answer").oninput = count;
$("redo").onclick = () => {
  $("to-answer").textContent = "去作答 ↓";
  $("review-actions").hidden = document.querySelector(".review-choices").hidden = true;
  switchReview("submit-answer");
  $("answer").readOnly = false;
  $("answer-area").querySelector("button").hidden = false;
  $("answer-area").querySelector(".fine").hidden = false;
  $("answer").focus();
  $("answer").scrollIntoView({block:"center"});
};

async function submit(path, payload, grading) {
  if (pending) return;
  const signature = JSON.stringify([path,payload]);
  if (request?.signature !== signature) request = {signature, id:crypto.randomUUID().replaceAll("-","")};
  pending = true;
  $("problem").hidden = true;
  $("busy").hidden = false;
  $("busy").textContent = grading ? "正在核对你的解题过程，请稍候…" : "正在按你的要求出题，请稍候…";
  const field = $(grading ? "answer-area" : "options");
  field.disabled = true;
  try {
    const q = await api(path, {...payload, requestId:request.id});
    request = null;
    history.replaceState(null,"","/practice?id=" + q.id);
    records = [{id:q.id, event_id:q.eventId, plan_id:q.planId, task_id:q.taskId, title:q.exercise.title,
      attempts:q.attempts.length, updated:q.attempts[0]?.created || q.created},...records.filter(r => r.id !== q.id)];
    showExercise(q);
    const target = $(grading ? "verdict" : "topic");
    target.focus({preventScroll:true});
    (grading ? document.querySelector(".answer-pane") : $("exercise")).scrollIntoView({block:"start"});
  } catch (err) {
    error(err);
  } finally {
    window.dispatchEvent(new Event("ai-finished"));
    pending = false;
    field.disabled = false;
    $("busy").hidden = true;
  }
}
$("generate").onsubmit = event => {
  event.preventDefault();
  const data = {eventId:plan?.eventId || Number($("event").value), difficulty:new FormData(event.target).get("level"), notes:$("notes").value};
  if (task) Object.assign(data, {planId:plan.id, taskId:task.taskId, revision:plan.revision});
  submit("practice",data,false);
};
$("submit-answer").onsubmit = event => {
  event.preventDefault();
  if ($("answer").readOnly) return;
  if (!$("answer").value.trim()) return error(Error("先写下你的答案或思路，再提交评价。"));
  submit("practice/" + current.id,{answer:$("answer").value},true);
};

async function init() {
  try {
    ({records,events} = await api("practice"));
    if (sessionStorage.getItem("removed-training")) {
      sessionStorage.removeItem("removed-training");
      $("history").prepend(element("p","已删除本题及相关作答。","notice"));
    }
    if (params.has("id")) {
      if (!/^[1-9]\d{0,17}$/.test(params.get("id"))) throw Error("无效的练习编号。");
      showExercise(await api("practice/" + params.get("id")));
    } else {
      if (params.has("plan") || params.has("task")) {
        if (!/^[1-9]\d{0,17}$/.test(params.get("plan"))) throw Error("无效的计划编号。");
        plan = await api("plans/" + params.get("plan"));
        plan.weeks.forEach((w,i) => {
          const t = w.tasks.find(t => t.taskId === Number(params.get("task")));
          if (t) task = {...t, week:i+1, focus:w.focus};
        });
        if (!task) throw Error("任务已变化，请重新打开备赛计划。");
      }
      setup();
    }
  } catch (err) {
    error(err);
  } finally {
    $("loading").hidden = true;
    $("studio").hidden = false;
    if (records) showHistory();
    if (location.hash === "#history") {
      if (current) $("history-dialog").showModal();
      else $("history").scrollIntoView();
    }
  }
}
window.addEventListener("beforeunload", event => {
  if (!$("answer").readOnly && $("answer").value.trim() &&
      $("answer").value !== (current?.attempts[0]?.answer || "")) {
    event.preventDefault();
    event.returnValue = true;
  }
});
window.addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
init();


const removeDialog = $("remove-dialog");
$("delete-question").onclick = () => requestRemoval();
$("keep").onclick = () => removeDialog.close();
removeDialog.oncancel = e => { if (pending) e.preventDefault(); };

function requestRemoval(attempt) {
  if (pending || !current) return;
  if (!$("answer").readOnly && $("answer").value.trim() && $("answer").value !== (current.attempts[0]?.answer || "")) {
    return error(Error("你有尚未提交的答案，请先保存到其他地方或清空输入框。"));
  }
  $("remove-title").textContent = attempt ? "删除本次作答和评价？" : "删除这道练习？";
  $("remove-topic").textContent = current.exercise.title;
  $("remove-note").textContent = (attempt ?
    "将删除 " + stamp(attempt.created) + " 的作答及评价，保留题目和其他作答。" :
    "将删除题目以及全部 " + current.attempts.length + " 次作答和评价。") +
    "计划和打卡不受影响。删除后无法恢复。";
  $("remove-error").textContent = "";
  $("remove").onclick = async () => {
    if (pending) return;
    pending = $("keep").disabled = $("remove").disabled = true;
    $("remove").textContent = "正在删除…";
    try {
      const result = await api("practice/"+current.id, {
        op:attempt ? "deleteAttempt" : "deleteQuestion",attemptId:attempt?.id,
        attempts:current.attempts.map(a=>a.id)
      },"PUT");
      removeDialog.close();
      if (result.deleted) {
        sessionStorage.setItem("removed-training","1");
        location.replace("/practice#history");
        return;
      }
      request = null;
      const row = records.find(r=>r.id===current.id);
      if (row) {
        row.attempts = result.attempts.length;
        row.updated = result.attempts[0]?.created || result.created;
      }
      showExercise(result);
      $("removed-attempt").hidden = false;
    } catch (err) {
      $("remove-error").textContent = err.message;
    } finally {
      pending = $("keep").disabled = $("remove").disabled = false;
      $("remove").textContent = "确认删除";
    }
  };
  removeDialog.showModal();
}
