#define Title "大学生智能选赛与备赛助手"
[Setup]
AppId={{4110A7FC-282B-4824-834F-0DD96F3C802D}
AppName={#Title}
AppVersion=2.2.0.1
VersionInfoVersion=2.2.0.1
VersionInfoDescription={#Title} 2.2 测试版 1
AppVerName={#Title} 2.2 测试版 1
DefaultDirName={localappdata}\Programs\ContestAssistant
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=no
WizardStyle=modern
SetupIconFile=app.ico
UninstallDisplayIcon={app}\ContestAssistant.exe
OutputDir=dist
OutputBaseFilename=ContestAssistant-2.2-beta1-Setup-x64
Compression=lzma2/fast
SolidCompression=yes
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "zhcn"; MessagesFile: "{#Resources}\ChineseSimplified.isl"

[Files]
Source: "dist\ContestAssistant\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "{#Resources}\WebView2Setup.exe"; Flags: dontcopy

[InstallDelete]
; These packaged UI files belong to the retired 2.0 local editor.
Type: files; Name: "{app}\_internal\admin.html"
Type: files; Name: "{app}\_internal\admin.js"
Type: files; Name: "{app}\_internal\admin.css"

[Icons]
Name: "{userdesktop}\{#Title}"; Filename: "{app}\ContestAssistant.exe"
Name: "{userprograms}\{#Title}"; Filename: "{app}\ContestAssistant.exe"

[Run]
Filename: "{app}\ContestAssistant.exe"; Description: "启动{#Title}"; Flags: nowait postinstall skipifsilent

[Code]
function HasRuntime: Boolean;
var
  Version: String;
  Key: String;
begin
  Key := 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Result := (RegQueryStringValue(HKLM32, Key, 'pv', Version) or
             RegQueryStringValue(HKCU, Key, 'pv', Version)) and
             (Version <> '') and (Version <> '0.0.0.0');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if not HasRuntime then begin
    ExtractTemporaryFile('WebView2Setup.exe');
    if not Exec(ExpandConstant('{tmp}\WebView2Setup.exe'), '/silent /install', '', SW_HIDE,
                ewWaitUntilTerminated, Code) or not HasRuntime then
      Result := '缺少 Microsoft Edge WebView2 运行时。请联网后重试，或先从微软官网安装 WebView2。';
  end;
end;
