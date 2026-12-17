#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
知网（CNKI）单篇 PDF 静默获取与 Zotero 联动助手。

基于本机独立 Chrome（CDP 远程调试，默认 127.0.0.1:9229）：
  - 不触碰日常 Chrome 默认配置，不混用其他业务标签页。
  - 默认 direct 模式：真实点击详情页「PDF下载」，通过 CDP allowAndName 静默落盘并校验 %PDF-，不抢前台焦点。
  - 可选 zotero 模式：发送 Ctrl+Shift+S 触发 Zotero Connector + 茉莉花保存，轮询 127.0.0.1:23119 核验附件并复制归档。

合规边界：
  - 仅用于校园网/机构合法授权范围内的单篇辅助检索与获取。
  - 严禁绕过验证码、滑块或访问控制；检测到可视视口内（0 <= x, y）的真实安全验证时立即暂停并保留标签页。
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

CNKI_ADVSEARCH = "https://kns.cnki.net/kns/advsearch?dbcode=SCDB"
CAPTCHA_WORDS = (
    "安全验证",
    "请完成安全验证",
    "滑动验证",
    "点击验证",
    "人机验证",
    "拼图验证",
    "访问过于频繁",
    "异常访问",
)

# 显式绕过系统代理，避免 127.0.0.1:23119 被 Clash/Mihomo 截走
_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def safe_name(text: str, max_len: int = 130) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", text).strip()
    return cleaned[:max_len]


def is_real_pdf(path: Path, min_bytes: int = 10240) -> bool:
    try:
        if not path.is_file() or path.stat().st_size < min_bytes:
            return False
        with path.open("rb") as f:
            return f.read(5) == b"%PDF-"
    except OSError:
        return False


def check_visible_captcha(pg) -> str | None:
    """
    检测是否弹出真实可见的验证码/安全验证。
    注意：腾讯验证码 SDK 会把未触发节点预渲染在屏幕外（如 y = -999759），
    因此必须同时校验 is_visible() 与 bounding_box() 位于可视视口内。
    """
    try:
        url = (pg.url or "").lower()
        if "/verify/" in url or "captcha" in url:
            return "verify_url"
        for kw in CAPTCHA_WORDS:
            loc = pg.locator(f"text={kw}")
            cnt = loc.count()
            for i in range(min(cnt, 3)):
                el = loc.nth(i)
                if el.is_visible():
                    box = el.bounding_box()
                    if (
                        box
                        and box["width"] > 10
                        and box["height"] > 10
                        and 0 <= box["x"] < 3000
                        and 0 <= box["y"] < 2000
                    ):
                        return kw
    except Exception:
        pass
    return None


def zotero_alive(api_base: str) -> bool:
    try:
        with _NO_PROXY.open(f"{api_base}/users/0/items/top?limit=1", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def zotero_recent(api_base: str, limit: int = 12) -> list[dict]:
    url = f"{api_base}/users/0/items/top?limit={limit}&sort=dateAdded&direction=desc"
    with _NO_PROXY.open(url, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def zotero_children(api_base: str, key: str) -> list[dict]:
    url = f"{api_base}/users/0/items/{key}/children"
    with _NO_PROXY.open(url, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def find_zotero_pdf_after(
    api_base: str, storage_dir: Path, start_ts: float, title_hint: str
) -> tuple[dict, Path] | None:
    hint = re.sub(r"\W+", "", title_hint).lower()[:12]
    for it in zotero_recent(api_base, 12):
        data = it.get("data", {})
        if data.get("itemType", "").lower() not in (
            "journalarticle",
            "thesis",
            "conferencepaper",
            "report",
        ):
            continue
        added_raw = (data.get("dateAdded") or "").replace("Z", "+00:00")
        try:
            added_ts = datetime.fromisoformat(added_raw).timestamp()
        except ValueError:
            added_ts = start_ts
        if added_ts < start_ts - 15:
            continue
        title_norm = re.sub(r"\W+", "", data.get("title", "")).lower()
        if hint and hint not in title_norm and title_norm[:8] not in hint:
            continue
        for child in zotero_children(api_base, it["key"]):
            cd = child.get("data", {})
            if cd.get("itemType") == "attachment" and (
                cd.get("contentType") == "application/pdf"
                or str(cd.get("filename", "")).lower().endswith(".pdf")
            ):
                att_dir = storage_dir / child["key"]
                fn = cd.get("filename", "")
                if fn and is_real_pdf(att_dir / fn):
                    return data, att_dir / fn
                if att_dir.is_dir():
                    for f in att_dir.glob("*.pdf"):
                        if is_real_pdf(f):
                            return data, f
    return None


def build_filename(title: str, year: str = "", author: str = "") -> str:
    parts = [p for p in (year.strip(), author.strip(), title.strip()) if p]
    return safe_name("_".join(parts)) + ".pdf"


def build_filename_from_zotero(meta: dict, fallback_title: str) -> str:
    ym = re.search(r"(19|20)\d{2}", str(meta.get("date", "")))
    year = ym.group(0) if ym else ""
    creators = meta.get("creators") or []
    author = ""
    if creators:
        c0 = creators[0]
        author = (c0.get("lastName") or c0.get("name") or "").strip()
    title = (meta.get("title") or fallback_title).strip()
    return build_filename(title, year, author)


def send_ctrl_shift_s(page) -> None:
    """触发 Zotero Connector 扩展快捷键 Ctrl+Shift+S（Windows）。"""
    page.bring_to_front()
    page.wait_for_timeout(400)
    page.keyboard.press("Control+Shift+S")
    page.wait_for_timeout(200)
    if sys.platform == "win32":
        try:
            u32 = ctypes.windll.user32
            vk_ctrl, vk_shift, vk_s, keyup = 0x11, 0x10, 0x53, 0x0002
            u32.keybd_event(vk_ctrl, 0, 0, 0)
            u32.keybd_event(vk_shift, 0, 0, 0)
            u32.keybd_event(vk_s, 0, 0, 0)
            time.sleep(0.08)
            u32.keybd_event(vk_s, 0, keyup, 0)
            u32.keybd_event(vk_shift, 0, keyup, 0)
            u32.keybd_event(vk_ctrl, 0, keyup, 0)
        except Exception as exc:
            log(f"Win32 快捷键跳过: {exc}")


def open_advsearch_and_find(ctx, query: str):
    """复用已有知网高级检索页或新开独立标签页检索（不抢前台）。"""
    pg = None
    for existing in ctx.pages:
        if "kns.cnki.net/kns/advsearch" in (existing.url or ""):
            pg = existing
            break
    if pg is None:
        pg = ctx.new_page()
        pg.goto(CNKI_ADVSEARCH, wait_until="domcontentloaded", timeout=30000)
        pg.wait_for_timeout(3500)

    cap = check_visible_captcha(pg)
    if cap:
        pg.wait_for_timeout(3000)
        cap = check_visible_captcha(pg)
    if cap:
        log(f"BLOCKED_CAPTCHA_SEARCH: {cap} | 请在独立 Chrome 中手动完成验证后重试")
        return pg, None

    inp = pg.locator("#txt_1_value1, input.search-input, #txt_SearchText").first
    inp.wait_for(state="visible", timeout=15000)
    inp.fill(query)

    btn = pg.locator(
        "div.gjSearch.container div.search, input.btn-search, button.btn-search, div.search"
    ).first
    if btn.count() > 0:
        btn.evaluate("el => el.click()")
    else:
        inp.press("Enter")
    pg.wait_for_timeout(4500)

    cap = check_visible_captcha(pg)
    if cap:
        log(f"BLOCKED_CAPTCHA_RESULTS: {cap} | 请在独立 Chrome 中手动完成验证")
        return pg, None

    norm_q = re.sub(r"\W+", "", query).lower()
    links = pg.locator("a.fz14")
    cnt = links.count()
    log(f"结果页命中链接数: {cnt}")
    for i in range(min(cnt, 20)):
        a = links.nth(i)
        txt = (a.inner_text() or "").strip()
        if norm_q[:10] in re.sub(r"\W+", "", txt).lower():
            return pg, (txt, a)
    if cnt > 0:
        a = links.first
        return pg, ((a.inner_text() or "").strip(), a)
    return pg, None


def main() -> None:
    ap = argparse.ArgumentParser(description="知网单篇 PDF 静默获取与 Zotero 联动助手")
    ap.add_argument("query", help="目标论文标题（推荐精确篇名）或关键词")
    ap.add_argument("--out-dir", default=".", help="PDF 归档目录")
    ap.add_argument("--year", default="", help="可选：用于 direct 模式命名的年份（如 2026）")
    ap.add_argument("--author", default="", help="可选：用于 direct 模式命名的第一作者")
    ap.add_argument(
        "--mode",
        choices=["direct", "zotero"],
        default="direct",
        help="direct=后台静默直下（默认）；zotero=通过 Zotero Connector + 茉莉花保存",
    )
    ap.add_argument("--cdp-url", default="http://127.0.0.1:9229", help="独立 Chrome CDP 地址")
    ap.add_argument("--zotero-api", default="http://127.0.0.1:23119/api", help="Zotero 本地 API")
    ap.add_argument(
        "--zotero-storage",
        default=str(Path.home() / "Zotero" / "storage"),
        help="Zotero storage 目录路径（zotero 模式必填）",
    )
    ap.add_argument("--reuse-url", default="", help="可选：复用已打开且 URL 含该子串的详情页")
    args = ap.parse_args()

    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    storage_dir = Path(args.zotero_storage).expanduser().resolve()

    if args.mode == "zotero" and not zotero_alive(args.zotero_api):
        log(f"ERROR: Zotero 本地 API 不可达 ({args.zotero_api})，请先启动 Zotero 并启用本地 API。")
        sys.exit(1)

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(args.cdp_url)
        ctx = browser.contexts[0]
        detail = None
        title = args.query

        if args.reuse_url:
            for existing in ctx.pages:
                if args.reuse_url in (existing.url or ""):
                    detail = existing
                    title = (existing.title() or args.query).replace(" - 中国知网", "").strip()
                    log(f"复用已开详情页: {title}")
                    break

        if detail is None:
            _, found = open_advsearch_and_find(ctx, args.query)
            if not found:
                log("未找到匹配文章或触发真实验证，已停止。")
                sys.exit(2)
            title, link = found
            log(f"匹配结果: {title}")
            with ctx.expect_page(timeout=15000) as pinfo:
                link.click()
            detail = pinfo.value
            detail.wait_for_load_state("domcontentloaded", timeout=30000)
            detail.wait_for_timeout(2500)

        cap = check_visible_captcha(detail)
        if cap:
            log(f"BLOCKED_CAPTCHA_DETAIL: {cap} | 请在独立 Chrome 中手动完成验证后重试")
            sys.exit(3)

        if args.mode == "zotero":
            start_ts = time.time()
            for attempt in range(1, 3):
                log(f"触发 Zotero Connector 保存 (第 {attempt} 次)...")
                send_ctrl_shift_s(detail)
                for _ in range(7):
                    time.sleep(2)
                    hit = find_zotero_pdf_after(args.zotero_api, storage_dir, start_ts, title)
                    if hit:
                        meta, pdf_path = hit
                        dst = out_dir / build_filename_from_zotero(meta, title)
                        shutil.copy2(pdf_path, dst)
                        log(f"SUCCESS_ZOTERO: {dst} ({dst.stat().st_size} bytes)")
                        try:
                            detail.close()
                        except Exception:
                            pass
                        return
                log("本轮暂未检测到 PDF 附件...")
            log("Zotero Connector 未能在 2 轮内捕获 PDF；可改用 --mode direct。")
            sys.exit(4)

        # direct 模式：CDP 静默落盘 + %PDF- 校验
        tmp_dir = Path(tempfile.mkdtemp(prefix="cnki_dl_"))
        cdp = browser.new_browser_cdp_session()
        try:
            cdp.send(
                "Browser.setDownloadBehavior",
                {"behavior": "allowAndName", "downloadPath": str(tmp_dir), "eventsEnabled": True},
            )
            pdf_btn = detail.locator("#pdfDown, a:has-text('PDF下载')").first
            if pdf_btn.count() == 0:
                log("NO_PDF_BTN: 该页面未找到 PDF下载 按钮（可能仅有 CAJ）")
                sys.exit(5)

            before = set(os.listdir(tmp_dir))
            before_pages = set(ctx.pages)
            pdf_btn.click()

            t0 = time.time()
            while time.time() - t0 < 30:
                for fn in set(os.listdir(tmp_dir)) - before:
                    if fn.endswith((".crdownload", ".tmp")):
                        continue
                    fp = tmp_dir / fn
                    if is_real_pdf(fp):
                        dst = out_dir / build_filename(title, args.year, args.author)
                        shutil.move(str(fp), str(dst))
                        log(f"SUCCESS_DIRECT: {dst} ({dst.stat().st_size} bytes)")
                        try:
                            detail.close()
                        except Exception:
                            pass
                        return

                for np in [x for x in ctx.pages if x not in before_pages]:
                    u = np.url or ""
                    if "ErrorMsg" in u:
                        msg = (np.locator("body").inner_text(timeout=2000) or "").strip()[:200]
                        log(f"DOWNLOAD_ERROR_PAGE: {msg}")
                        sys.exit(6)
                    c = check_visible_captcha(np)
                    if c:
                        log(f"BLOCKED_CAPTCHA_DOWNLOAD: {c} | 请手动完成验证后重试")
                        sys.exit(3)
                time.sleep(0.8)

            log("TIMEOUT: 30 秒内未检测到完整 PDF 文件。")
            sys.exit(7)
        finally:
            try:
                cdp.send("Browser.setDownloadBehavior", {"behavior": "default"})
            except Exception:
                pass
            shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
