param(
    [string]$Python = "python",
    [string]$ISCC = "ISCC.exe",
    [string]$Resources = "$PSScriptRoot\build\resources",
    [switch]$AppOnly
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$site = (Get-Content -LiteralPath "cloud_site.txt" -Raw -Encoding UTF8).Trim()
if ($site -cnotmatch '^https://[a-z0-9][a-z0-9-]{0,61}[a-z0-9]?\.netlify\.app$') {throw "Missing or invalid catalogue origin"}
$assets = "style.css","ask.js","home.html","detail.html",
          "home.css","home.js","campus.css","campus.svg","stickers.svg","plane.svg",
          "plans.html","plans.js","plans.css","practice.html","practice.js","practice.css",
          "desktop_ui.js","desktop_ui.css","cloud_site.txt",
          "selection.html","selection.js","selection.css","compass.svg",
          "settings.html","settings.js","cmc.json","demand-surface.png","app.png"
$extra = foreach ($file in $assets) { "--add-data"; "$file;." }
& $Python -m PyInstaller --name ContestAssistant --icon app.ico --version-file version_info.txt --windowed --onedir --noconfirm --clean --noupx --log-level WARN --specpath . --hidden-import webview.platforms.edgechromium @extra desktop.py
if ($LASTEXITCODE -ne 0) {throw "PyInstaller failed"}
foreach ($file in $assets) {
    $copy = Join-Path $PSScriptRoot "dist\ContestAssistant\_internal\$file"
    if (!(Test-Path -LiteralPath $copy) -or (Get-FileHash -LiteralPath $copy).Hash -ne (Get-FileHash -LiteralPath $file).Hash) {
        throw "Missing or outdated asset: $file"
    }
}
foreach ($file in (Get-ChildItem -Path "dist\ContestAssistant" -File -Recurse)) {
    if ($file.Name -match '^(admin\.(js|css|html)|trial-id|prefer-trial|\.env(\..*)?)$|\.(sqlite3?|db|dpapi)(-.*)?$') {throw "Unexpected private or admin file: $file"}
}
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
Get-FileHash -LiteralPath "dist\ContestAssistant-3.0-rc1-Setup-x64.exe"
