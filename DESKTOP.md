# 大学生智能选赛与备赛助手 · Windows 2.1 测试版 1

在 Windows 10/11 x64 上运行 `ContestAssistant-2.1-beta1-Setup-x64.exe`，完成后双击桌面快捷方式。安装包已包含 Python 运行环境。没有 WebView2 时，请联网让安装向导补装。测试安装包未进行代码签名，Windows 可能显示未知发布者。

## 第一次使用

- 在「赛事目录」按 Ctrl + K 搜索名称或简称，例如 CMC、大英赛、蓝桥杯，打开详情可直接制订计划或练题。
- 在「AI 智能选赛」选择方向、填写能力自评和可用时间。进入推荐结果后，可将本次资料带入备赛计划。
- 在「我的备赛」生成计划、勾选已完成任务，或预览调整并确认保存。恢复到上一个安排后，最新打卡仍然保留。首页显示最近创建且尚未完成的计划。
- 点击任务旁的「开始训练」，也可以在「模拟训练」直接选比赛练习。题目先保存，作答经评价后会保留每次尝试。关窗前请先提交，未提交的文字没有写入数据库。编程题按文字分析，不执行代码。
- 初次使用时首页显示入门提示。如果已有未完成的计划，点击「继续备赛」即可返回任务。
- 在首页「赛事目录」旁查看同步状态。点击状态可以进入「应用设置」检查更新。应用启动时及此后每小时自动检查。已有详情页可重新打开读取新资料。

## 云端赛事管理

公开目录从 `https://contest-admin.netlify.app/api/catalogue` 读取。管理员通过独立的云端站点维护公开赛事。桌面端只读公共目录。网页本机管理仍可独立使用，修改不会发布到云端。不要在客户端存放后台密码。

首次接受云端目录前，数据目录的 backups 文件夹会保存一份 guide-before-cloud 备份。赛事、赛程、通知、能力要求与反馈邮箱以云端为准，本地账户记录和学习进度保留。版本倒退、缺项、编号碰撞或写入失败时继续使用本机缓存。云端新赛事编号从 10001 开始。


## 联网、费用和本地数据

- 查询已保存的赛事、查看已有计划和训练记录、打卡可离线使用。外部通知和 AI 服务需要联网。
- 在「应用设置」保存自己的 DeepSeek 密钥。优先使用 Windows 当前账户通过 DPAPI 加密的本机密钥，未配置时读取 `DEEPSEEK_API_KEY`。移除密钥不会修改环境变量。设置页只说明密钥来源和可读取状态，可用一次真实提问检查网络、权限和余额。
- 使用 AI 时会按需发送赛事资料、个人情况、计划任务、问题或答案，费用由使用的密钥账户承担。不要输入个人隐私或密码。
- 数据库位于 `%LOCALAPPDATA%\ContestAssistant\data\guide.sqlite3`，加密密钥位于 `%LOCALAPPDATA%\ContestAssistant\deepseek.dpapi`。卸载保留数据，勿分享或提交这些文件。网页版仍使用项目下的 `data` 目录，两份库独立，后续编辑不自动同步。

## 从 1.0 或 2.0 升级

先退出正在运行的窗口，保留旧安装包并备份数据。直接运行新版安装包，沿用原应用标识、安装目录和快捷方式。首次用新版打开旧桌面库时，应用会先在 `data\backups` 建立 SQLite 备份，再补充表和赛事资料。升级不会自动从其他目录导入网页数据库。切回旧版前请分别备份两个版本的数据。

## 源码运行与打包

在 Windows x64 的 PowerShell 7 中，使用隔离的 Python 环境。测试环境使用 Python 3.10.11、PyWebview 6.1、PyInstaller 6.17.0 和 Inno Setup 6.7.3。请勿使用 Python 3.10.0 进行打包。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop.txt
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe desktop.py
```

源码启动的桌面窗口与安装版默认使用同一个用户数据目录。自动化测试使用临时数据和假密钥。WebView2 窗口启动时创建临时本地服务，用一次性入口换取仅当前窗口使用的会话，退出时关闭服务。旧版 server.py 不开放设置接口。

检查源码根目录的 `cloud_site.txt` 已填入正式站点根地址，当前构建只允许 HTTPS 的 netlify.app 站点。将 Inno Setup 编译器 ISCC.exe 加入 PATH，或通过 -ISCC 传入完整路径，然后运行以下命令。

```powershell
.\build.ps1 -Python .\.venv\Scripts\python.exe
```

脚本按清单打包学生端资源，排除本地管理员静态页面及用户数据库，校验微软 WebView2 引导程序的签名和中文语言文件的哈希值。编译器可从 Inno Setup 官方网站获取，中文语言资源来自 kira-96 的 Inno Setup 简体中文翻译。用 -AppOnly 可跳过安装包制作。最终只分发 dist\ContestAssistant-2.1-beta1-Setup-x64.exe，不需要复制构建目录、数据库或开发环境。
