param(
    [string]$Python = "python",
    [string]$ISCC = "ISCC.exe",
    [string]$Resources = "$PSScriptRoot\build\resources",
    [switch]$AppOnly
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$assets = "admin.css","admin.html","admin.js","style.css","ask.js","index.html","detail.html",
          "plans.html","plans.js","plans.css",
          "selection.html","selection.js","selection.css","compass.svg",
          "settings.html","settings.js","cmc.json","demand-surface.png","app.png"
$extra = foreach ($file in $assets) { "--add-data"; "$file;." }
& $Python -m PyInstaller --name ContestAssistant --icon app.ico --windowed --onedir --noconfirm --clean --noupx --log-level WARN --specpath . --hidden-import webview.platforms.edgechromium @extra desktop.py
if ($LASTEXITCODE) {throw "PyInstaller failed"}
if ($AppOnly) {return}
[void][IO.Directory]::CreateDirectory($Resources)
$bootstrap = Join-Path $Resources "WebView2Setup.exe"
$lang = Join-Path $Resources "ChineseSimplified.isl"
if (!(Test-Path -LiteralPath $bootstrap)){
    Invoke-WebRequest "https://go.microsoft.com/fwlink/p/?LinkId=2124703" -OutFile $bootstrap
}
$sig = Get-AuthenticodeSignature -FilePath $bootstrap
if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch 'CN=Microsoft Corporation,') {throw "Invalid WebView2 signature"}
if (!(Test-Path -LiteralPath $lang)){
    Invoke-WebRequest "https://raw.githubusercontent.com/kira-96/Inno-Setup-Chinese-Simplified-Translation/master/ChineseSimplified.isl" -OutFile $lang
}
if ((Get-FileHash -LiteralPath $lang).Hash -ne "BF0751FA176569C6FAA2F6E17ED2734617BEF325D5CC06EAE030FDD0258EE778") {throw "Review the changed Chinese installer language file before use"}
& $ISCC "/DResources=$((Resolve-Path -LiteralPath $Resources).Path)" /Qp setup.iss
if ($LASTEXITCODE) {throw "Inno Setup failed"}
