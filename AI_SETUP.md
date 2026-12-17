# AI Agent 一键配置手册（`AI_SETUP.md`）

> 本文件专为 **Antigravity / Claude Code / Codex / Cursor** 等具备终端与文件读写能力的 AI Agent 编写。请严格按顺序执行，保持幂等性，遇人工门禁立即暂停。

## 0. 执行前必须确认的 2 项输入（切勿猜测）

1. **`ZOTERO_DATA_DIR`**：用户的 Zotero 数据目录路径（默认 `C:\Users\<USER>\Zotero`；若用户希望复用 `OneDrive\Zotero\data`，必须先执行备份并在完成后设置本地常驻）。
2. **`RESEARCH_ROOT`**：用户的科研文献归档根目录（例如 `D:\科研工作区`）。

*(严禁向用户索要任何密码、Cookie、Token 或将其写入仓库文件。)*

---

## 1. 环境预检（只读）

在 Windows PowerShell 中检查：
- Python 3.10+ 是否可用（注意避开 WindowsApps 占位符 `python.exe`）。
- Chrome 是否安装在 `C:\Program Files\Google\Chrome\Application\chrome.exe`。
- Zotero 是否已安装（`C:\Program Files\Zotero\zotero.exe`、`D:\Zotero\zotero.exe` 或 `%LOCALAPPDATA%\Zotero\zotero.exe`）。
- CDP 端口 `9229` 是否已监听（`http://127.0.0.1:9229/json/version`）。
- Zotero 本地端口 `23119` 是否已监听（**必须绕过系统代理**，使用 `curl.exe --noproxy "*"` 或 Python `ProxyHandler({})`）。

---

## 2. 安装 Zotero 10（若未安装）

1. 获取官方最新 Windows x64 安装包（`https://www.zotero.org/download/client/dl?channel=release&platform=win-x64`）。
2. 静默安装：
   ```powershell
   Start-Process -FilePath "<installer.exe>" -ArgumentList "/S" -Wait
   ```
3. 核验 `C:\Program Files\Zotero\zotero.exe`（或用户自定义路径）存在。

---

## 3. 下载茉莉花插件（Jasminum）

1. 查询 `https://api.github.com/repos/l0o0/jasminum/releases/latest`，下载最新 `.xpi` 到本地工具目录。
2. 读出 `.xpi` 内 `manifest.json` 的 `browser_specific_settings.zotero`（或 `applications.zotero`），核验 `strict_min_version` / `strict_max_version` 与当前已装 Zotero 版本兼容。

---

## 4. 运行 `scripts/setup_zotero.ps1`（注意 UTF-8 BOM）

```powershell
# 如在 PowerShell 5.1 运行且文件缺少 BOM，先确保 UTF-8 BOM
$p = ".\scripts\setup_zotero.ps1"
[IO.File]::WriteAllText((Resolve-Path $p), [IO.File]::ReadAllText((Resolve-Path $p), [Text.Encoding]::UTF8), (New-Object System.Text.UTF8Encoding $true))

powershell -NoProfile -ExecutionPolicy Bypass -File $p `
  -DataDir "<ZOTERO_DATA_DIR>" `
  -JasminumXpi "<path-to-jasminum.xpi>" `
  -SkipOneDriveWarning   # 仅当用户明确要求留在 OneDrive 时添加
```

该脚本会自动完成：
1. 若 `<ZOTERO_DATA_DIR>\zotero.sqlite` 已存在，自动复制一份带时间戳的备份到 `zotero.sqlite.bak_<YYYYMMDD_HHMMSS>`；
2. 若尚无配置档，调用 `zotero.exe -CreateProfile` 创建默认配置档；
3. 写入 `user.js`（启用 `httpServer.enabled`、`httpServer.localAPI.enabled`、`autoDisableScopes=0`，并指向 `<ZOTERO_DATA_DIR>`）；
4. 将茉莉花 `.xpi` 复制到 `<profile>\extensions\jasminum@linxzh.com.xpi`；
5. 若 `<ZOTERO_DATA_DIR>` 位于 OneDrive，执行 `attrib +P -U /S "<ZOTERO_DATA_DIR>\*"` 避免 `POST /connector/ping` 被仅联机占位文件（`0x400000`）阻塞。

---

## 5. 准备 Python 虚拟环境与 Playwright

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
# 无需下载 Playwright 内置 Chromium，本方案通过 CDP 连接本机独立 Chrome
```

---

## 6. 准备独立 AI Chrome（端口 `9229`）与 Zotero Connector

**严禁强杀或触碰用户日常 Chrome 的默认 `User Data`。**

1. 若 `127.0.0.1:9229` 未监听，请启动独立实例（或提示用户运行）：
   ```powershell
   Start-Process "C:\Program Files\Google\Chrome\Application\chrome.exe" -ArgumentList `
     "--remote-debugging-port=9229", `
     "--user-data-dir=$HOME\.ai-research-chrome", `
     "--no-first-run", `
     "--no-default-browser-check"
   ```
2. 检查独立配置目录下是否已安装 Zotero Connector（扩展 ID：`ekhagklcjbdpajgpjgmbionohlpdbjgc`）。
3. 若未安装，在 `9229` Chrome 中新开标签页访问：
   `https://chromewebstore.google.com/detail/zotero-connector/ekhagklcjbdpajgpjgmbionohlpdbjgc`

---

## 7. 【人工门禁】暂停并提示用户完成 2 次点击

向用户输出清晰提示，等待用户回复确认后再继续：
1. 在刚刚打开的 `9229` 独立 Chrome 商店页点击 **「添加至 Chrome」** 安装 Zotero Connector（Chrome 142+ 不支持 `--load-extension`）。
2. 双击桌面 **Zotero** 图标启动它（命令行拉起的 GUI 进程可能随非交互会话退出被回收；如刚固定 OneDrive 文件，请待仅联机计数归 0 后重启一次）。

---

## 8. 核验与可选规则安装

1. **检查 OneDrive 仅联机计数**（若使用 OneDrive）：确认 `0x400000` 文件数为 `0`。
2. **核验 Zotero 23119**（绕过系统代理）：
   - `GET http://127.0.0.1:23119/connector/ping` → `200`
   - `POST http://127.0.0.1:23119/connector/ping`（`Content-Type: application/json`，body `{}`）→ `200` 且返回含 `downloadAssociatedFiles` 的 JSON。
   - 若 `GET` 为 200 而 `POST` 超时，等待 OneDrive 同步完成后重启 Zotero。
3. **核验茉莉花激活**：检查 `<profile>\extensions.json` 中 `jasminum@linxzh.com` 为 `active: true`。
4. **核验 Connector 状态**：打开 `chrome-extension://ekhagklcjbdpajgpjgmbionohlpdbjgc/preferences/preferences.html#general`，确认显示 `Zotero is currently available.`。
5. **可选——安装 Agent 规则模板**：询问用户是否将 `templates/literature-filing-rule.md` 与 `templates/local-tool-habits-rule.md` 复制到其 Agent 全局规则目录（如 `~/.gemini/config/rules/`）或工作区 `.agents/rules/`，并将其中的占位路径替换为 `<RESEARCH_ROOT>`。
6. **端到端单篇冒烟测试**：经用户确认后，选取 1 篇用户校园网有权访问的论文运行 `scripts/cnki_fetch.py`（`--mode direct`），核验 `%PDF-` 文件头与命名；**若在可视视口内遇到真实验证码，立即暂停交由用户手动完成**。
