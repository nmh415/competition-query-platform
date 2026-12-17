# 大学生智能选赛与备赛助手 · 第一轮

## 使用

在 Windows 10/11 x64 运行 ContestAssistant-1.0-Setup-x64.exe。向导会创建桌面和开始菜单快捷方式，完成后可直接启动。缺少 WebView2 时，安装程序需要联网让微软引导程序补装。应用内查询和编辑使用本机数据库，赛事问答和外部通知需要联网。

- 在首页搜索“数学”“数学建模”或“CMC”，点击赛事行进入对应详情。
- 右上角“赛事管理”可登录、编辑或新增。新电脑的首次使用者自行设置管理密码。已有管理密码的数据库继续使用原密码。
- 右上角“应用设置”可保存或移除 DeepSeek 密钥，保存后下一次提问生效。状态只表示密钥来源和能否解密。是否有权限、余额和网络需实际提问确认。
- 密钥使用 Windows DPAPI 按当前用户加密，存放在 %LOCALAPPDATA%\ContestAssistant\deepseek.dpapi。没有本机密钥时尝试读取 DEEPSEEK_API_KEY。移除操作不会修改已有环境变量。不要把密钥、数据目录或账号信息提交到仓库。
- 桌面数据库是 %LOCALAPPDATA%\ContestAssistant\data\guide.sqlite3。旧网页启动方式继续使用项目 data 目录。两份库相互独立，此后请统一在桌面版修改。备份或更换数据库前请退出所有应用窗口，保留原文件，勿直接覆盖有新修改的数据库。
- 卸载仅删除程序和快捷方式。用户数据保留在上述目录，若不再使用，建议先在设置中移除密钥，再另行备份或清理个人数据。

## 源码运行与打包

在 Windows x64 的 PowerShell 7 中，使用隔离的 Python 环境。本轮使用 Python 3.10.11、PyWebview 6.1、PyInstaller 6.17.0 和 Inno Setup 6.7.3。请勿使用 Python 3.10.0 进行打包。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop.txt
.\.venv\Scripts\python.exe -m unittest -v test_desktop
.\.venv\Scripts\python.exe desktop.py
```

源码启动的桌面窗口与安装版默认使用同一个用户数据目录。自动化测试使用临时数据和假密钥。WebView2 窗口启动时创建临时本地服务，用一次性入口换取仅当前窗口使用的会话，退出时关闭服务。旧版 server.py 不开放设置接口。

将 Inno Setup 编译器 ISCC.exe 加入 PATH，或通过 -ISCC 传入完整路径，然后运行以下命令。

```powershell
.\build.ps1 -Python .\.venv\Scripts\python.exe
```

脚本按清单打包应用资源，校验微软 WebView2 引导程序的签名和中文语言文件的哈希值。编译器可从 Inno Setup 官方网站获取，中文语言资源来自 kira-96 的 Inno Setup 简体中文翻译。用 -AppOnly 可跳过安装包制作。最终只分发 dist\ContestAssistant-1.0-Setup-x64.exe，不需要复制构建目录、数据库或开发环境。
