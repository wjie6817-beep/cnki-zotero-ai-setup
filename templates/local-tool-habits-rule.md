---
trigger: model_decision
description: "在 Windows PowerShell 5.1 执行中文脚本、导出 Excel CSV、调用 9229 独立 Chrome 访问知网或访问 Zotero 本地 API 时激活的实操习惯。"
---

# 本机工具与脚本实操习惯（模板）

1. **Windows PowerShell 5.1 与编码**：
   - 含中文路径的 `.ps1` 脚本与供 Windows Excel 双击打开的 `.csv` 文件，统一保存为 **UTF-8 with BOM**。
   - 跨盘搬运大目录优先用 `robocopy` 并校验文件数与字节数后再删源；同盘改名若根目录被占用，新建目标目录逐项移动子目录。
2. **知网（CNKI）与独立 Chrome（CDP 9229）**：
   - 避开会丢 `Referer` 的内置 webview，默认在独立 Chrome（`9229`）开独立新标签页操作，绝不混用其他业务标签页。
   - 运行期间不调用 `bring_to_front()` 抢前台；通过 CDP `Browser.setDownloadBehavior(behavior="allowAndName")` 静默落盘并校验 `%PDF-` 文件头，结束后重置为 `default`。
   - **假验证码防误判**：腾讯验证码 SDK 会把未触发节点预渲染在屏幕外（如 `y = -999759`），必须同时校验 `is_visible()` 且 `bounding_box()` 位于可视视口内（`0 <= x < 3000, 0 <= y < 2000`）；仅在真实弹出时暂停交由人工完成。
3. **Zotero 本地 API 与代理**：
   - Python 访问 `127.0.0.1:23119` 须用 `urllib.request.build_opener(urllib.request.ProxyHandler({}))` 绕过系统代理。
   - 若 `GET /connector/ping` 返回 200 而 `POST` 超时，检查 `OneDrive` 数据目录是否含仅联机占位文件（`0x400000`），用 `attrib +P -U` 固定到本地并重启 Zotero。
   - 在独立 Chrome 下载外文开放获取 PDF 时，避免 `context.request.get()`（会绕过 Chrome 系统代理），改在同源标签页触发 `<a download>` 走 Chrome 原生代理。
