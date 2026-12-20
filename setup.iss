#define Title "大学生智能选赛与备赛助手"
[Setup]
AppId={{4110A7FC-282B-4824-834F-0DD96F3C802D}
AppName={#Title}
AppVersion=3.0.0.2
VersionInfoVersion=3.0.0.2
VersionInfoDescription={#Title} 3.0 RC2 候选版
AppVerName={#Title} 3.0 RC2 候选版
DefaultDirName={localappdata}\Programs\ContestAssistant
PrivilegesRequired=lowest
Uninstallable=not IsVerificationCopy
CreateUninstallRegKey=not IsVerificationCopy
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
OutputBaseFilename=ContestAssistant-3.0-rc2-Setup-x64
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
; The 3.0 desktop catalogue uses home.html instead of the old index.
Type: files; Name: "{app}\_internal\index.html"
; These packaged UI files belong to the retired 2.0 local editor.
Type: files; Name: "{app}\_internal\admin.html"
Type: files; Name: "{app}\_internal\admin.js"
Type: files; Name: "{app}\_internal\admin.css"

[Icons]
Name: "{userdesktop}\{#Title}"; Filename: "{app}\ContestAssistant.exe"; Check: not IsVerificationCopy
Name: "{userprograms}\{#Title}"; Filename: "{app}\ContestAssistant.exe"; Check: not IsVerificationCopy

[Run]
Filename: "{app}\ContestAssistant.exe"; Description: "启动{#Title}"; Flags: nowait postinstall skipifsilent

[Code]
// Silent QA installs can verify the actual package in an isolated staging directory.
// Ordinary installations keep their existing AppId, shortcuts and uninstall entry.
function IsVerificationCopy: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:VerifyCopy|0}') = '1');
end;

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
