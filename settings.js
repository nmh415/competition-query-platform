const form = document.querySelector("#key-form");
const input = document.querySelector("#api-key");
const clear = document.querySelector("#clear-key");
const state = document.querySelector("#key-state");
const help = document.querySelector("#key-help");
const feedback = document.querySelector("#key-feedback");

const mode = document.querySelector("#switch-mode");
const quota = document.querySelector("#quota");
const refresh = document.querySelector("#refresh-quota");
const panel = document.querySelector("#quota-panel");
const meter = document.querySelector("#quota-bar");
const hint = document.querySelector("#quota-hint");
let preferTrial = false;
let sequence = 0;

async function checkQuota() {
  const current = ++sequence;
  sessionStorage.removeItem("trial-balance");
  refresh.disabled = true;
  hint.textContent = "";
  meter.hidden = true;
  quota.textContent = "正在查询今日剩余次数…";
  try {
    const response = await fetch("/api/trial");
    const data = await response.json();
    if (current !== sequence) return;
    if (!response.ok) {
      quota.textContent = "暂时查不到额度";
      hint.textContent = data.error;
      return;
    }
    meter.max = data.limit;
    meter.value = data.remaining;
    meter.hidden = false;
    panel.dataset.low = String(data.remaining <= 1 || Boolean(data.message));
    quota.textContent = "今日剩余 " + data.remaining + " / " + data.limit + " 次";
    hint.textContent = data.message || (data.remaining === 1 ? "仅剩一次。出题后还需要一次才能评价答案。" : "北京时间零点恢复。出题和评价各用一次。");
  } catch {
    if (current === sequence) quota.textContent = "查不到额度，请检查网络后刷新。";
  } finally {
    if (current === sequence) refresh.disabled = false;
  }
}
refresh.onclick = checkQuota;
mode.onclick = () => {
  if (!preferTrial || confirm("切换后，下次 AI 请求将使用你的个人密钥并由个人账户付费。确认切换？"))
    settings({trial: !preferTrial});
};

async function settings(payload) {
  const changeMode = payload && "trial" in payload;
  mode.disabled = true;
  const options = payload ? {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload)} : {};
  for (const button of form.querySelectorAll("button")) button.disabled = true;
  input.readOnly = true;
  feedback.textContent = "";
  feedback.classList.remove("error");
  try {
    const response = await fetch("/api/settings", changeMode ? {} : options);
    const result = await response.json();
    if (!response.ok) throw Error(result.error);
    const choice = await fetch("/api/trial-mode", changeMode ? options : {});
    const data = await choice.json();
    if (!choice.ok) throw Error(data.error);
    preferTrial = data.preferred;
    const hasKey = result.local !== "empty" || result.environment;
    const trial = preferTrial || !hasKey;
    clear.hidden = result.local === "empty";
    mode.hidden = !hasKey;
    mode.textContent = preferTrial ? "切换到个人密钥" : "切换到共享体验";
    panel.hidden = !trial;
    if (result.local === "unreadable") document.querySelector("#key-options").open = true;
    if (trial) {
      state.textContent = "共享体验";
      help.textContent = "共享额度用完后会暂停，不会自动切换到个人账户。全站或同一网络的额度可能提前用完。";
      checkQuota();
    } else {
      ++sequence;
      state.textContent = result.local === "saved" ? "个人密钥 · 本机保存" : "个人密钥 · 环境变量";
      help.textContent = "直连 DeepSeek，费用由个人账户承担。"
        + (result.local === "saved" ? (result.environment ? "移除后使用环境变量中的密钥。" : "移除后改用共享体验。") : "保存后优先使用本机密钥。");
      if (result.local === "unreadable") {
        state.textContent = "密钥无法解密";
        help.textContent = "请重新保存密钥，或切换到共享体验。";
      }
    }
    if (payload) {
      sessionStorage.removeItem("trial-balance");
      input.value = "";
      feedback.textContent = changeMode ? "已切换服务。" : payload.clear ? "已移除本机密钥。" :
        (trial ? "已加密保存。当前仍使用共享体验，可在上方切换。" : "已加密保存，下次使用 AI 时生效。");
    }
  } catch (error) {
    if (!payload) state.textContent = "读取失败";
    feedback.classList.add("error");
    feedback.textContent = error instanceof TypeError ? "暂时无法连接本机服务，请重新打开应用。" : error.message;
  } finally {
    mode.disabled = false;
    input.readOnly = false;
    for (const button of form.querySelectorAll("button")) button.disabled = false;
  }
}
form.addEventListener("submit", event => {
  event.preventDefault();
  if (!preferTrial && input.value.trim().length >= 12 &&
      !confirm("保存后将直接使用个人密钥，费用由你的 DeepSeek 账户承担。确认保存？")) return;
  settings({key: input.value});
});
clear.addEventListener("click", () => {
  if (window.confirm("确认移除当前 Windows 账户保存的本机密钥？")) settings({clear: true});
});
settings();
