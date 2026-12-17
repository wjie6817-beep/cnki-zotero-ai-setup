param(
    [Parameter(Mandatory = $false)]
    [string]$ZoteroExe = "C:\Program Files\Zotero\zotero.exe",

    [Parameter(Mandatory = $false)]
    [string]$DataDir = (Join-Path $env:USERPROFILE "Zotero"),

    [Parameter(Mandatory = $false)]
    [string]$JasminumXpi = "",

    [Parameter(Mandatory = $false)]
    [switch]$SkipOneDriveWarning
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $ZoteroExe)) {
    throw "未找到 Zotero 可执行文件: $ZoteroExe"
}

$DataDir = [System.IO.Path]::GetFullPath($DataDir)
if (-not (Test-Path -LiteralPath $DataDir)) {
    New-Item -ItemType Directory -Path $DataDir -Force | Out-Null
}

# 1. 若已有 zotero.sqlite，先保留时间戳备份
$sqlite = Join-Path $DataDir "zotero.sqlite"
if (Test-Path -LiteralPath $sqlite) {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $bak = Join-Path $DataDir "zotero.sqlite.bak_$stamp"
    Copy-Item -LiteralPath $sqlite -Destination $bak -Force
    Write-Output "[OK] 已备份现有数据库至: $bak"
}

# 2. 若目录位于 OneDrive，固定为“始终保留在此设备上”避免转换器握手超时
if ($DataDir -match "OneDrive") {
    Write-Output "[INFO] 检测到数据目录位于 OneDrive，正在标记为始终保留在此设备上..."
    & attrib +P -U /S "$DataDir\*" 2>$null
    $cloudLeft = (Get-ChildItem -LiteralPath $DataDir -Recurse -File -ErrorAction SilentlyContinue |
        Where-Object { ([int]$_.Attributes -band 0x400000) -ne 0 }).Count
    Write-Output "[INFO] 当前剩余仅联机文件数: $cloudLeft（请等待其归零后再启动 Zotero）"
}

# 3. 停止运行中的 Zotero 实例
Get-Process -Name zotero -ErrorAction SilentlyContinue | ForEach-Object { $_.CloseMainWindow() | Out-Null }
Start-Sleep -Seconds 2
Get-Process -Name zotero -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1

# 4. 确保存在默认配置档
$zoteroAppData = Join-Path $env:APPDATA "Zotero\Zotero"
if (-not (Test-Path -LiteralPath (Join-Path $zoteroAppData "profiles.ini"))) {
    $seedDir = Join-Path $zoteroAppData "Profiles\default.init"
    New-Item -ItemType Directory -Path $seedDir -Force | Out-Null
    $p = Start-Process -FilePath $ZoteroExe -ArgumentList "-CreateProfile", "default `"$seedDir`"" -PassThru -Wait
    Write-Output "[OK] 已创建默认配置档 (exit=$($p.ExitCode))"
}

# 解析 profiles.ini 中 Path 指向的实际配置档
$ini = Get-Content -LiteralPath (Join-Path $zoteroAppData "profiles.ini") -Raw
if ($ini -match '(?m)^Path=(.+)$') {
    $relPath = $Matches[1].Trim().Replace('/', '\')
    $profDir = if ([System.IO.Path]::IsPathRooted($relPath)) { $relPath } else { Join-Path $zoteroAppData $relPath }
} else {
    $profDir = (Get-ChildItem -LiteralPath (Join-Path $zoteroAppData "Profiles") -Directory | Select-Object -First 1).FullName
}
Write-Output "[OK] 目标配置档: $profDir"
Remove-Item -LiteralPath (Join-Path $profDir "parent.lock") -Force -ErrorAction SilentlyContinue

# 5. 写入 user.js（路径需双反斜杠转义）
$escapedDataDir = $DataDir.Replace('\', '\\')
$warnLine = if ($SkipOneDriveWarning) {
    'user_pref("extensions.zotero.warnOnUnsafeDataDir", false);'
} else {
    '// 若明确希望保留在云同步目录，可取消注释下一行（规避 Zotero 10.0.11 filePicker 初始化异常）' + "`n" + '// user_pref("extensions.zotero.warnOnUnsafeDataDir", false);'
}

$userJs = @"
user_pref("extensions.zotero.useDataDir", true);
user_pref("extensions.zotero.dataDir", "$escapedDataDir");
user_pref("extensions.zotero.httpServer.enabled", true);
user_pref("extensions.zotero.httpServer.localAPI.enabled", true);
user_pref("extensions.autoDisableScopes", 0);
user_pref("extensions.enabledScopes", 15);
$warnLine
"@
[IO.File]::WriteAllText((Join-Path $profDir "user.js"), $userJs, [Text.Encoding]::UTF8)
Write-Output "[OK] 已写入 user.js（本地 API 127.0.0.1:23119 已启用）"

# 6. 可选：侧载茉莉花插件 (.xpi)
if ($JasminumXpi) {
    if (-not (Test-Path -LiteralPath $JasminumXpi)) {
        throw "未找到茉莉花插件文件: $JasminumXpi"
    }
    $extDir = Join-Path $profDir "extensions"
    New-Item -ItemType Directory -Path $extDir -Force | Out-Null
    Copy-Item -LiteralPath $JasminumXpi -Destination (Join-Path $extDir "jasminum@linxzh.com.xpi") -Force
    Write-Output "[OK] 已预装茉莉花插件: jasminum@linxzh.com.xpi"
}

Write-Output ""
Write-Output "[DONE] 配置完成。请双击桌面 Zotero 图标启动（勿仅在非交互终端内拉起）。"
