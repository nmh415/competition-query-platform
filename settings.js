const form = document.querySelector("#key-form");
const input = document.querySelector("#api-key");
const clear = document.querySelector("#clear-key");
const state = document.querySelector("#key-state");
const help = document.querySelector("#key-help");
const feedback = document.querySelector("#key-feedback");

async function settings(payload) {
  const options = payload ? {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload)} : {};
  for (const button of form.querySelectorAll("button")) button.disabled = true;
  input.readOnly = true;
  feedback.textContent = "";
  feedback.classList.remove("error");
  try {
    const response = await fetch("/api/settings", options);
    const result = await response.json();
    if (!response.ok) throw Error(result.error);
    clear.hidden = result.local === "empty";
    if (result.local === "unreadable") {
      state.textContent = "密钥无法解密";
      help.textContent = "请在原 Windows 账户下打开，或重新保存密钥。";
    } else if (result.local === "saved") {
      state.textContent = "已保存本机密钥";
      help.textContent = "新密钥保存后立即生效。" + (result.environment ? "移除后将恢复使用环境变量中的密钥。" : "移除后将暂停所有 AI 功能。");
    } else if (result.environment) {
      state.textContent = "使用环境变量";
      help.textContent = "已读取 DEEPSEEK_API_KEY。保存本机密钥后优先使用新密钥，不会修改系统环境变量。";
    } else {
      state.textContent = "未配置";
      help.textContent = "没有密钥也能查看赛事、同步资料和打卡。可通过下方链接前往开放平台创建密钥。";
    }
    if (payload) {
      input.value = "";
      feedback.textContent = payload.clear ? "已移除本机密钥。" : "已加密保存。下次使用 AI 功能时将使用新密钥。";
    }
  } catch (error) {
    if (!payload) state.textContent = "读取失败";
    feedback.classList.add("error");
    feedback.textContent = error instanceof TypeError ? "暂时无法连接本机服务，请重新打开应用。" : error.message;
  } finally {
    input.readOnly = false;
    for (const button of form.querySelectorAll("button")) button.disabled = false;
  }
}
form.addEventListener("submit", event => {
  event.preventDefault();
  settings({key: input.value});
});
clear.addEventListener("click", () => {
  if (window.confirm("确认移除当前 Windows 账户保存的本机密钥？")) settings({clear: true});
});
settings();
if (location.hash === "#ai-key") input.focus({preventScroll:true});
