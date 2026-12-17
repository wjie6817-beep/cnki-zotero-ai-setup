# CNKI + Zotero + 茉莉花：面向 AI Agent 的中文文献合规工作流

**A Reproducible, AI-Ready Workflow for CNKI, Zotero 10, and Jasminum under Campus-Network Authorization**

> **核心定位**：面向使用 **Antigravity / Claude Code / Codex / Cursor** 的中文社科与经济学研究者，提供一套**经 Windows 11 + Zotero 10.0.11 + Chrome CDP 真机实测验证**的中文文献检索、PDF 静默获取、题录联动与主题归档方案。附带 **AI 一键配置 Runbook（`AI_SETUP.md`）** 与 **6 个高隐蔽性底层排坑实录**。
>
> **合规声明**：本仓库**不包含**任何绕过付费墙、破解验证码、伪造请求头或无节制批量爬取的代码。一切检索与获取均须以用户合法拥有的**校园网机构 IP 授权**或个人权限为前提，并严格遵守所属高校图书馆与数据库服务条款。

---

## 导言：为什么传统“浏览器插件 / AI 子代理”方案屡屡受挫？

在中文学术生产中，研究者往往希望打通一条极简闭环：**给定研究问题 → 在知网（CNKI）筛选核心文献 → 获取规范命名的 PDF → 沉淀至 Zotero 与对应课题目录**。然而，在 Windows 环境下直接将 AI Agent 接入知网与最新版 Zotero 时，绝大多数尝试会卡在几个高度隐蔽的工程断层上：

1. **跨页 `Referer` 丢失**：部分 IDE 内置 webview 浏览器在 `kns.cnki.net → bar.cnki.net` 跳转时会剥离来源页头（`sec-fetch-site: none`），哪怕**人工手动点击**“PDF下载”也会触发 `来源应用不正确(01)`。
2. **“幽灵验证码”误判**：知网接入的腾讯验证码 SDK 会将未触发的「安全验证」DOM 节点预渲染在屏幕之外（实测坐标 `y = -999,759 px`），基于 `body.inner_text()` 甚至 `is_visible()` 的常规脚本会持续产生假阳性中断。
3. **云同步占位导致的 Zotero 握手死锁**：当 Zotero 10 的数据目录位于 OneDrive 且开启“文件随选”时，数百个转换器 `.js` 文件处于仅联机占位状态，导致浏览器 Zotero Connector 的 `POST /connector/ping` 无限超时（而 `GET` 却返回 `200`）。
4. **本地与外文的双重代理陷阱**：在 Clash/Mihomo 规则模式下，Python `urllib` 可能将 `127.0.0.1:23119` 错误导向系统代理；而 Playwright `APIRequestContext.get` 又可能绕过 Chrome 系统代理导致外文开放获取 PDF 直连超时。

本仓库将上述排查经验收敛为**两个脚本、两份规则模板与一份 AI 可执行配置手册**，让后来者可以直接交给自己的 AI 编程/科研助手完成部署，而非在环境排错中消耗研究精力。

---

## 一、系统架构与双模式分工

本方案以**独立原生 Chrome（CDP 远程调试端口，如 `9229`）**作为统一浏览器底座——既与日常 Chrome 完全隔离（不触碰默认配置与账号），又保留完整原生 `Referer` 与 Cookie 持久性：

```mermaid
flowchart TD
    A["输入研究主题 / 精确篇名"] --> B["独立 Chrome (CDP 9229)<br/>官方高级检索入口 advsearch"]
    B --> C{"可视视口内是否出现<br/>真实安全验证？"}
    C -- "是（0 <= x,y）" --> D["立即暂停，保留标签页<br/>由人工手动完成验证"]
    D --> E["进入论文详情页"]
    C -- "否（忽略屏外预渲染节点）" --> E
    E --> F{"选择获取模式"}
    F -- "direct（默认·后台静默）" --> G["真实点击 PDF下载<br/>CDP allowAndName 落盘"]
    F -- "zotero（题录联动）" --> H["Zotero Connector (Ctrl+Shift+S)<br/>+ 茉莉花 (Jasminum) 转换器"]
    G --> I["校验 %PDF- 文件头与体积"]
    H --> J["校验 127.0.0.1:23119 条目与 PDF 附件"]
    I --> K["按主题与「书/文分离」规范归档<br/>年份_第一作者_标题.pdf"]
    J --> K
```

### 为什么提供双模式？

| 维度 | `direct` 模式（默认推荐） | `zotero` 模式（题录联动） |
|---|---|---|
| **核心优势** | **真正后台静默**，不抢占操作系统前台焦点，不弹“另存为”窗口，实测单篇约 13 秒落盘 | 自动通过 **茉莉花（Jasminum）** 拉取完整中文题录（作者、刊名、卷期、摘要）并入库 Zotero |
| **依赖条件** | 仅需 9229 独立 Chrome + 校园网权限 | 需同时运行 Zotero 10 + 茉莉花 + Chrome 商店 Zotero Connector |
| **适用场景** | 写作间隙随手补下 1–3 篇单文，不希望打断当前打字窗口 | 需要同步沉淀标准 Zotero 题录与 BibTeX/RIS 引用 |
| **已知局限** | 不自动写入 Zotero 数据库（需另行拖入或传 `--author/--year`） | Chrome 扩展快捷键 `Ctrl+Shift+S` 在不激活 Chrome 窗口时可能无法送达 |

---

## 二、AI 一键配置（直接复制给你的 AI Agent）

克隆本仓库（或让 AI 读取仓库中的 [`AI_SETUP.md`](./AI_SETUP.md)）后，将下面这段提示词直接粘贴给 **Antigravity / Claude Code / Codex / Cursor**：

```text
请阅读本仓库根目录的 AI_SETUP.md，并在我的 Windows 电脑上按步骤完成「CNKI + Zotero 10 + 茉莉花」科研文献工作流的自动化安装与配置。

请先向我确认以下 2 个路径（若我未指定则按括号内默认值处理）：
1. Zotero 数据目录路径（默认：C:\Users\<用户名>\Zotero，若我已有 OneDrive 旧库请先询问是否复用并务必先备份 zotero.sqlite）。
2. 默认文献归档根目录（例如：D:\我的科研工作区）。

严格安全与边界要求：
- 严禁强杀或修改我日常使用的默认 Chrome 配置（必须使用独立 --user-data-dir 与 CDP 端口 9229）。
- 凡涉及已有 zotero.sqlite，任何写入前必须先在安全位置保留带日期的完整备份。
- 不要尝试绕过 Chrome 142+ 的扩展限制；对于 Zotero Connector，请在 9229 独立 Chrome 中打开官方 Chrome 应用商店页，暂停提示我手动点击「添加至 Chrome」。
- 凡在测试阶段遇到真实可视验证码/滑块，立即暂停交由我手动完成，严禁尝试绕过。
- 每完成一步输出清晰的状态回执；全部完成后运行 1 次自检并汇报结果（Zotero 23119 GET/POST、茉莉花激活状态、Connector 握手状态）。
```

> **提示**：整个过程中唯一需要人工介入的操作仅有 **2 处**（均源于操作系统与浏览器安全机制）：
> 1. 在 `9229` 独立 Chrome 打开的商店页中手动点击 **「添加至 Chrome」** 安装 Zotero Connector；
> 2. 双击桌面 Zotero 图标首次/重启启动（避免非交互终端退出时回收 GUI 进程）。

---

## 三、核心排坑实录（经真机验证）

以下六个问题均在 `Windows 11 + PowerShell 5.1 + Chrome 159 + Zotero 10.0.11 + Jasminum 1.1.48` 环境下实际复现并完成源码/网络层定位：

### 1. 知网下载报 `来源应用不正确(01)`
- **现象**：在部分 IDE 内置 webview 浏览器中，即使手动点击论文详情页「PDF下载」，跳转 `bar.cnki.net` 仍报错 `来源应用不正确(01)`。
- **根因**：网络面板显示 `bar.cnki.net` 请求头中 `sec-fetch-site` 为 `none`，内置 webview 在跨标签页（`target="_blank"`）跳转时丢失了来源页 `Referer`。
- **解法**：改用完整原生 Chrome（独立 `--user-data-dir` + `--remote-debugging-port=9229`），从检索结果页点击标题进入详情页，再真实点击「PDF下载」。

### 2. 腾讯验证码 SDK 的“幽灵弹窗”（`y = -999,759`）
- **现象**：肉眼完全看不到验证码、输入框可直接打字，但脚本反复报告检测到「安全验证」。
- **根因**：检查 DOM `getBoundingClientRect()` 发现，`tencent-captcha-dy__footer-title` 节点被 SDK 预渲染在 **`y = -999,759.125 px`** 处（`display: block; visibility: visible; opacity: 1`），因此同时穿透了 `inner_text()` 与 Playwright `is_visible()` 检测。
- **解法**：在判定验证码前增加**可视视口坐标校验**（仅当 `width > 10 && height > 10 && 0 <= x < 3000 && 0 <= y < 2000` 时才认定为真实弹出，并立即暂停交由人工处理）。

### 3. Zotero 10.0.11 启动报 `filePicker.mjs:51` 错误
- **现象**：首次启动并指向位于 OneDrive 的旧数据目录时，Zotero 弹出“数据目录位于云同步文件夹”警告；若用户点击「是（更换目录）」，弹窗崩溃并抛出 `init@chrome://zotero/content/modules/filePicker.mjs:51:12`。
- **根因**：查看 `app\omni.ja` 中 `dataDirectory.js:522`（`checkForUnsafeLocation`），启动阶段主窗口尚未完成初始化即调用 `this.choose(true)`，在 Zotero 10.0.11 中会触发 `filePicker` 异常。
- **解法**：若你明确选择**继续保留**现有目录（强烈建议先完整备份 `zotero.sqlite`），可在 `user.js` 中写入 Zotero 官方提供的 `user_pref("extensions.zotero.warnOnUnsafeDataDir", false);`（等效于勾选“不再显示此警告”并点“否”）。

### 4. `GET /connector/ping` 返回 200，但 `POST` 无限超时
- **现象**：浏览器 Zotero Connector 显示 `Zotero is currently unavailable`，手动在浏览器打开 `http://127.0.0.1:23119/connector/ping` 却正常显示 `Zotero is running`。
- **根因**：排查 `server_connector.js` 的 `Ping.init` 发现，`POST` 请求会等待 `Zotero.Translators.getTranslatorsHash()` 扫描 `data\translators\` 下全部转换器文件（实测 850 个 `.js`）。当其中部分文件处于 OneDrive **仅联机（Files On-Demand，属性 `0x400000`）** 状态时，握手会阻塞在逐个下载占位文件上。
- **解法**：执行 `attrib +P -U /S "<你的data目录>\*"` 将全部数据与转换器标记为**「始终保留在此设备上」**，待仅联机计数归零后重启 Zotero 即可秒回 `200 OK`。

### 5. 本地 API 与外文 PDF 的双重代理陷阱
- **现象**：在开启系统代理（如 Clash 规则模式）的 Windows 环境下，Python 访问 `127.0.0.1:23119` 可能超时；而在 Playwright 中调用 `context.request.get()` 拉取外文开放获取 PDF 时又可能 `ETIMEDOUT`。
- **解法**：
  - 访问 `127.0.0.1:23119` 一律使用 `urllib.request.build_opener(urllib.request.ProxyHandler({}))` 显式绕过代理；
  - 在 `9229` Chrome 中保存外文直链 PDF 时，避免使用 `context.request.get()`，改在**同源标签页**内触发 `<a download>` 走 Chrome 原生代理 + CDP `allowAndName` 静默落盘。

### 6. `Ctrl+Shift+S` 后台失效与 Windows 编码细节
- **现象**：Playwright `keyboard.press("Control+Shift+S")` 无法触发 Chrome 扩展快捷键；PowerShell 5.1 运行含中文路径的 `.ps1` 报乱码；Excel 双击无 BOM 的 UTF-8 `.csv` 乱码。
- **解法**：日常静默下载默认走 `--mode direct`（不依赖前台快捷键）；`.ps1` 脚本与供 Excel 打开的 `.csv` 模板统一保存为 **UTF-8 with BOM**。

---

## 四、仓库结构与快速使用

```text
cnki-zotero-ai-setup/
├── README.md                          # 本文档（架构、一键配置 Prompt、排坑实录）
├── AI_SETUP.md                        # 供 AI Agent 直接执行的幂等安装与验收 Runbook
├── requirements.txt                   # Python 依赖（playwright）
├── scripts/
│   ├── cnki_fetch.py                  # 知网检索与双模式（direct / zotero）获取脚本
│   └── setup_zotero.ps1               # Windows Zotero 10 配置与茉莉花预装脚本
└── templates/
    ├── literature-filing-rule.md      # 文献与书籍按主题分离归档的 Agent 规则模板
    └── local-tool-habits-rule.md      # Windows / Chrome CDP / Zotero 实操习惯模板
```

### 手动运行示例

```powershell
# 1. 安装依赖（建议使用独立 venv）
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. 启动独立 AI Chrome（与日常 Chrome 隔离）
& "C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --remote-debugging-port=9229 `
  --user-data-dir="$HOME\.ai-research-chrome" `
  --no-first-run --no-default-browser-check

# 3. 后台静默下载单篇知网 PDF 并规范归档（推荐精确篇名）
.\.venv\Scripts\python.exe scripts\cnki_fetch.py "你的目标论文标题" `
  --year 2026 --author "第一作者" `
  --out-dir "D:\我的科研工作区\02_论文与投稿\某课题\文献\论文" `
  --mode direct

# 4. 如需通过 Zotero Connector + 茉莉花保存题录与 PDF
.\.venv\Scripts\python.exe scripts\cnki_fetch.py "你的目标论文标题" `
  --out-dir "D:\我的科研工作区\02_论文与投稿\某课题\文献\论文" `
  --zotero-storage "$HOME\OneDrive\Zotero\data\storage" `
  --mode zotero
```

### Clash / Mihomo 分流参考

在代理配置的 `rules:` **顶部**追加以下片段（切勿覆盖整份配置）：

```yaml
- DOMAIN-SUFFIX,cnki.net,DIRECT
# 如需同时访问校内 Web of Science 订阅，确认直连有效后再取消注释：
# - DOMAIN-SUFFIX,webofscience.com,DIRECT
# - DOMAIN-SUFFIX,webofknowledge.com,DIRECT
# - DOMAIN-SUFFIX,clarivate.com,DIRECT
```

---

## 五、注意事项与学术合规边界

1. **授权与访问频率**：校园网 IP 免登录**不等于**允许自动化批量爬取。请仅作单篇/小规模辅助检索与下载，下载前由研究者人工确认选题与范围，严格遵守本校图书馆《电子资源合理使用规定》与知网用户协议，避免导致机构 IP 受限。
2. **禁止绕过安全机制**：本脚本在检测到可视视口内的验证码、滑块或限流提示时会立即退出并保留标签页，请由研究者手动完成，切勿接入任何打码或绕过工具。
3. **Zotero 与 OneDrive 数据安全**：Zotero 官方明确提示，将活动 `zotero.sqlite` 置于云同步目录存在并发写入损坏风险。更稳妥的长期方案是将 **`zotero.sqlite` 放本地磁盘**、仅将 **PDF 作为链接附件存放在 OneDrive**；若确需沿用云端数据目录，务必确保「始终保留在此设备上」、**不同时在两台电脑打开 Zotero**，并定期备份 `zotero.sqlite`。
4. **隐私与未发表成果红线**：若你将本仓库的规则模板接入第三方网页端模型或共享池，**严禁**上传未发表论文完整稿件、涉密/内部项目稿、匿名审稿材料、受限微观数据或任何账号凭据。

---

## License

[MIT](./LICENSE)
