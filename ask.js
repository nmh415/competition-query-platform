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
  statusLine.textContent = "正在查询本届资料并等待 DeepSeek 回答……";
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
    statusLine.textContent = "未能取得答复，请确认本地网站仍在运行后重试。";
    statusLine.classList.add("ask-error");
  } finally {
    window.dispatchEvent(new Event("ai-finished"));
    submit.disabled = false;
    input.readOnly = false;
    form.removeAttribute("aria-busy");
  }
});
