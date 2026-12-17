"use strict";

const byId = id => document.getElementById(id);
const editor = byId("editor");
const auth = byId("auth");
const form = byId("event-form");
const authForm = byId("auth-form");
const fieldNames = ["name", "abbr", "edition", "status", "organizer", "format", "groups", "registration", "intro", "task", "audience", "benefits", "school_signup", "school_award"];
const roleNames = {notice:"组委会通知", schedule:"报名和参赛须知", paper:"论文格式规范", problems:"本届真题"};
let eventId = null;
let revision = null;
let setup = false;
let dirty = false;
let saving = false;

async function request(path, method = "GET", data) {
  const options = {method, cache: "no-store"};
  if (data !== undefined) {
    options.headers = {"Content-Type": "application/json"};
    options.body = JSON.stringify(data);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("连接不到本地服务，请确认启动网站的窗口仍在运行。");
  }
  const result = await response.json();
  if (!response.ok) {
    const error = new Error(result.error || "请求未完成，请重试。");
    error.status = response.status;
    throw error;
  }
  return result;
}

function status(message, error = false) {
  byId("status").textContent = message;
  byId("status").classList.toggle("error", error);
}

function changed() {
  dirty = true;
  status("有未保存的修改");
}

function appendRow(container, template, title, values) {
  const row = byId(template).content.firstElementChild.cloneNode(true);
  if (title) row.querySelector("legend").textContent = title;
  for (const input of row.querySelectorAll("[data-key]")) {
    input.value = values[input.dataset.key] || "";
  }
  container.append(row);
  return row;
}

function addLink(kind, values = {}) {
  const role = values.role || "";
  const title = roleNames[role] || (kind === "school" ? "学校通知" : "官方资料");
  const row = appendRow(byId(kind + "-editor"), "link-row", title, values);
  row.dataset.role = role;
  row.querySelector(".remove").onclick = () => {
    row.remove();
    changed();
    byId("add-" + kind).focus();
  };
  return row;
}

function addDate(values = {}) {
  const [day, clock] = (values.at || "").split("T");
  const row = appendRow(byId("dates-editor"), "date-row", "赛程节点", {...values, day, clock});
  const dayField = row.querySelector("[data-key=day]");
  const clockField = row.querySelector("[data-key=clock]");
  clockField.oninput = () => { dayField.required = !!clockField.value; };
  dayField.required = !!clock;
  row.querySelector(".remove").onclick = () => { row.remove(); changed(); byId("add-date").focus(); };
  return row;
}

function readRows(container) {
  return Array.from(container.querySelectorAll(".row"), row =>
    Object.fromEntries(Array.from(row.querySelectorAll("[data-key]"), input => [input.dataset.key, input.value]))
  );
}

function configureSuggestions(options) {
  const {domains, levels} = options;
  byId("area-list").replaceChildren(...Object.keys(domains).map(s => new Option(s, s)));
  byId("skill-list").replaceChildren(...Array.from(new Set(Object.values(domains).flat()), s => new Option(s, s)));
  byId("skill-row").content.querySelector("select").replaceChildren(
    new Option("请选择水平", ""), ...levels.map(s => new Option(s, s)));
}

function addSuggestion(kind, values = {}) {
  const row = appendRow(byId(kind + "-editor"), kind + "-row", "", values);
  row.querySelector(".remove").onclick = () => {
    row.remove();
    changed();
    byId("add-" + kind).focus();
  };
  return row;
}

for (const kind of ["area", "skill"]) {
  byId("add-" + kind).onclick = () => {
    addSuggestion(kind).querySelector("input").focus();
    changed();
  };
}

function showEditor() {
  auth.hidden = true;
  byId("manager").hidden = true;
  editor.hidden = false;
  byId("logout").hidden = false;
}

function fillEditor(data) {
  byId("score-grade").value = "";
  byId("score-members").value = "";
  byId("score-help").textContent = "";
  for (const name of fieldNames) form.elements[name].value = data[name] || "";
  for (const kind of ["dates", "official", "school"]) byId(kind + "-editor").replaceChildren();
  const req = data.requirements;
  byId("area-editor").replaceChildren();
  byId("skill-editor").replaceChildren();
  for (const name of req?.directions || []) addSuggestion("area", {name});
  for (const skill of req?.skills || []) addSuggestion("skill", skill);
  byId("majors").value = req?.majors || "";
  byId("practice-hours").value = req?.hours ?? "";
  data.dates.forEach(addDate);
  for (const kind of ["official", "school"]) data[kind].forEach(row => addLink(kind, row));
  revision = data.revision || null;
  eventId = data.id || null;
  byId("edit-title").textContent = data.name || "新增比赛";
  dirty = false;
  status("");
  showEditor();
  window.scrollTo(0, 0);
}

async function showList() {
  const records = await request("/api/events");
  configureSuggestions(await request("/api/selection/options"));
  byId("contact-email").value = (await request("/api/contact")).email;
  byId("contact-result").textContent = "";
  const list = byId("event-list");
  list.replaceChildren();
  for (const record of records) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pick-event";
    const name = document.createElement("strong");
    name.textContent = record.name;
    const edition = document.createElement("span");
    edition.textContent = [record.abbr, record.edition, record.status].filter(Boolean).join(" · ");
    button.append(name, edition);
    button.onclick = async () => {
      try { fillEditor(await request("/api/events/" + record.id)); }
      catch (error) { if (error.status === 401) showAuth(false); else byId("manager-status").textContent = error.message; }
    };
    list.append(button);
  }
  dirty = false;
  eventId = revision = null;
  auth.hidden = editor.hidden = true;
  byId("logout").hidden = byId("manager").hidden = false;
  byId("manager-status").textContent = "";
  window.scrollTo(0, 0);
}

byId("new-event").onclick = () => fillEditor({
  status: "待公布", school_signup: "待补充", school_award: "待补充", dates: [], official: [], school: []
});
byId("add-date").onclick = () => { const row = addDate(); changed(); row.querySelector("input").focus(); };
byId("back-list").onclick = async () => {
  if (saving || (dirty && !window.confirm("还有未保存的修改，确定返回列表吗？"))) return;
  try { await showList(); } catch (error) { if (error.status === 401) showAuth(false); else status(error.message, true); }
};

function showAuth(firstTime) {
  setup = firstTime;
  byId("manager").hidden = true;
  editor.hidden = true;
  byId("logout").hidden = true;
  auth.hidden = false;
  authForm.reset();
  byId("auth-title").textContent = setup ? "设置管理员密码" : "管理员登录";
  byId("auth-hint").textContent = setup ? "首次使用，请为这台电脑设置一个至少 8 个字符的管理密码。" : "输入你在这台电脑上设置的密码，即可编辑赛事。";
  authForm.elements.password.autocomplete = setup ? "new-password" : "current-password";
  byId("authenticate").textContent = setup ? "设置密码并进入" : "登录管理页";
  byId("confirm-label").hidden = !setup;
  authForm.elements.confirm.required = setup;
  byId("auth-error").textContent = "";
  authForm.elements.password.focus();
}

async function start() {
  try {
    const session = await request("/api/session");
    if (session.authenticated) await showList();
    else showAuth(session.setup);
    byId("loading").hidden = true;
  } catch (error) {
    byId("loading").textContent = error.message;
  }
}

authForm.addEventListener("submit", async event => {
  event.preventDefault();
  const password = authForm.elements.password.value;
  if (setup && password !== authForm.elements.confirm.value) {
    byId("auth-error").textContent = "两次输入的密码不一致。";
    return;
  }
  byId("authenticate").disabled = true;
  try {
    await request(setup ? "/api/setup" : "/api/login", "POST", {password});
    authForm.reset();
    if (dirty) {
      showEditor();
      status("已重新登录，可以继续保存。");
    } else {
      await showList();
    }
  } catch (error) {
    byId("auth-error").textContent = error.message;
  } finally {
    byId("authenticate").disabled = false;
  }
});

for (const kind of ["official", "school"]) {
  byId("add-" + kind).addEventListener("click", () => {
    const row = addLink(kind);
    changed();
    row.querySelector("input").focus();
  });
}

byId("contact-form").onsubmit = async event => {
  event.preventDefault();
  try {
    await request("/api/contact", "POST", {email: byId("contact-email").value.trim()});
    byId("contact-result").textContent = "已更新首页邮箱。";
  } catch (error) {
    byId("contact-result").textContent = error.message;
  }
};

byId("make-scores").onclick = async () => {
  const grade = byId("score-grade").value;
  const members = Number(byId("score-members").value);
  const help = byId("score-help");
  const field = form.elements.benefits;
  if (!grade || !members) {
    help.textContent = "请先选择赛事等级和获奖人数。";
    return;
  }
  const current = eventId;
  const old = field.value;
  try {
    const result = await request("/api/benefits", "POST", {grade, members, eventId: current});
    if (editor.hidden || current !== eventId || old !== field.value || saving) return;
    if (old.trim() && !window.confirm("用量表生成的内容替换现有说明？保存修改后才会发布。")) return;
    field.value = result.benefits;
    help.textContent = "已生成草稿，可编辑后保存。";
    changed();
    field.focus();
  } catch (error) {
    help.textContent = error.message;
  }
};

form.addEventListener("input", changed);
form.addEventListener("submit", async event => {
  event.preventDefault();
  if (saving) return;
  const data = {revision, requirements:{
    directions:readRows(byId("area-editor")).map(row => row.name),
    skills:readRows(byId("skill-editor")), majors:byId("majors").value,
    hours:byId("practice-hours").value === "" ? null : byId("practice-hours").valueAsNumber
  }};
  for (const name of fieldNames) data[name] = form.elements[name].value;
  data.dates = readRows(byId("dates-editor")).map(({label, day, clock, note}) => ({
    label, at: day && clock ? day + "T" + clock : day, note
  }));
  for (const kind of ["official", "school"]) {
    const container = byId(kind + "-editor");
    const rows = container.querySelectorAll(".row");
    data[kind] = readRows(container).map((link, i) => ({...link, role: rows[i].dataset.role}));
  }
  saving = true;
  byId("fields").disabled = byId("save").disabled = byId("logout").disabled = true;
  status("正在保存……");
  try {
    const result = await request(eventId ? "/api/events/" + eventId : "/api/events", eventId ? "PUT" : "POST", data);
    eventId = result.id;
    revision = result.revision;
    byId("edit-title").textContent = data.name;
    dirty = false;
    status("已保存，刷新学生页即可查看。");
  } catch (error) {
    if (error.status === 401) {
      showAuth(false);
      byId("auth-error").textContent = "请重新登录，此页已保留你填写的内容。";
    } else {
      status(error.message, true);
    }
  } finally {
    saving = false;
    byId("fields").disabled = byId("save").disabled = byId("logout").disabled = false;
  }
});

byId("logout").addEventListener("click", async () => {
  if (dirty && !window.confirm("还有未保存的修改，确定退出吗？")) return;
  try {
    await request("/api/logout", "POST", {});
    dirty = false;
    revision = null;
    showAuth(false);
  } catch (error) {
    status(error.message, true);
  }
});
window.addEventListener("beforeunload", event => {
  if (dirty) { event.preventDefault(); event.returnValue = ""; }
});
start();
