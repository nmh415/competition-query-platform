"""Student trial transport. Only structured task data and a random client ID leave this module."""
from http.client import HTTPException
import json
import re
import secrets
from threading import Lock
from urllib.error import HTTPError
from urllib.request import Request, build_opener

import catalogue_sync
import key_store
from competition_qa import QAError, NoRedirect

_lock = Lock()
MESSAGES = {
    "disabled": "共享体验暂未开放。你可以在应用设置中使用自己的密钥。",
    "total": "共享体验预算不足。可在应用设置中使用自己的密钥。",
    "daily": "全站今日体验额度不足，请明天再试。",
    "device": "本机今天的体验次数已用完，北京时间零点恢复。",
    "network": "当前网络今天的共享次数已用完，北京时间零点恢复。",
    "busy": "体验服务繁忙，请稍后再试。",
    "storage": "暂时无法核对体验额度，已暂停调用，请稍后再试。",
    "provider": "体验服务暂时无法连接模型，请稍后再试或联系管理员。",
    "invalid": "体验服务无法处理这份资料，请检查输入或更新应用。",
    "size": "资料超出体验容量，请减少内容或使用自己的密钥。",
    "timeout": "模型响应超时，请缩短备赛周期或稍后再试。",
    "incomplete": "模型未完成本次回答，请精简要求或缩短备赛周期。",
}


def preferred():
    return (key_store.APP_DIR / "prefer-trial").is_file()


def set_mode(payload):
    if set(payload) != {"trial"} or type(payload["trial"]) is not bool:
        raise ValueError("请选择有效的 AI 服务。")
    marker = key_store.APP_DIR / "prefer-trial"
    try:
        if payload["trial"]:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
        else:
            marker.unlink(missing_ok=True)
    except OSError:
        raise QAError(503, "无法保存选择，请检查本机数据目录权限。") from None
    return {"preferred": preferred()}


def device():
    path = key_store.APP_DIR / "trial-id"
    with _lock:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with path.open("x", encoding="ascii") as out:
                    out.write(secrets.token_hex(16))
            except FileExistsError:
                pass
            value = path.read_text(encoding="ascii")
            if re.fullmatch(r"[a-f0-9]{32}", value):
                return value
        except (OSError, UnicodeError):
            pass
        raise QAError(503, "无法读取体验标识，请检查本机数据目录。")


def send(task=None, content=None):
    site = catalogue_sync.site()
    if site != "https://contest-admin.netlify.app":
        raise QAError(503, MESSAGES["disabled"])
    body = {"device": device()}
    if task:
        body.update(task=task, content=content)
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw) > 65536:
        raise QAError(413, MESSAGES["size"])
    url = site + ("/api/trial" if task else "/api/trial/status")
    req = Request(url, raw, {"Content-Type": "application/json", "Accept": "application/json"})
    try:
        try:
            response = build_opener(NoRedirect).open(req, timeout=65 if task else 8)
        except HTTPError as exc:
            response = exc
        with response:
            data = json.loads(response.read(256000))
            if not isinstance(data, dict):
                raise ValueError
            if response.status != 200:
                code = data.get("code")
                raise QAError(429 if response.status == 429 else 503, MESSAGES.get(code, MESSAGES["disabled"]))
            if task and isinstance(data.get("answer"), dict):
                return data["answer"]
            if not task and type(data.get("remaining")) is int and type(data.get("limit")) is int:
                return dict(remaining=data["remaining"], limit=data["limit"],
                            message=MESSAGES.get(data.get("blocked"), ""))
    except (ValueError, TypeError):
        raise QAError(503, "体验服务暂不可用，请稍后再试。") from None
    except (OSError, HTTPException):
        raise QAError(503, "无法连接体验服务，请检查网络。离线仍可查赛事和打卡。") from None
    raise QAError(503, "体验服务返回异常，请稍后再试。")


def complete(prompt, content):
    import competition_qa
    import selection
    import plans
    import reschedule
    import practice
    tasks = {competition_qa.SYSTEM_PROMPT: "ask", selection.PROMPT: "select",
             plans.PROMPT: "plan", reschedule.PROMPT: "adjust",
             practice.CREATE: "exercise", practice.REVIEW: "review"}
    if prompt not in tasks:
        raise QAError(400, MESSAGES["invalid"])
    return send(tasks[prompt], content)
