#!/usr/bin/env python3
"""
展覽資料自動更新腳本（供 GitHub Actions 使用）

功能：
1. 讀取現有 exhibitions.json
2. 依 sources.yaml 抓取各官網，嘗試偵測日期變更或新公告
3. 產生簡單更新報告，必要時寫回 JSON
4. 回傳 exit code 0（有變更）或 0（無變更也正常，讓 workflow 決定是否 commit）

注意：
- 這是「半自動校對」設計，不是完整通用爬蟲。
- 官網改版時可能失效，需人工維護 sources.yaml 的選擇器或 date_hints。
- 建議每週跑一次 + 人工快速覆核。
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
import yaml
from bs4 import BeautifulSoup

# 路徑（以 repo 根目錄 = exhibition-site 為基準）
ROOT = Path(__file__).resolve().parents[1]
JSON_PATH = ROOT / "exhibitions.json"
SOURCES_PATH = Path(__file__).resolve().parent / "sources.yaml"
REPORT_PATH = ROOT / "update-report.md"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7,ja;q=0.6",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}

TIMEOUT = 25


def load_json() -> list[dict[str, Any]]:
    with open(JSON_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_json(data: list[dict[str, Any]]) -> None:
    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def load_sources() -> list[dict[str, Any]]:
    with open(SOURCES_PATH, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    return cfg.get("sources", [])


def fetch_text(url: str) -> str | None:
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        r.encoding = r.apparent_encoding or "utf-8"
        return r.text
    except Exception as e:
        print(f"  [WARN] 無法抓取 {url}: {e}", file=sys.stderr)
        return None


def extract_dates(html: str) -> list[str]:
    """粗略從頁面抽出可能的日期字串（YYYY-MM-DD 優先）。"""
    found: list[str] = []

    # ISO / 常見數字格式
    patterns = [
        r"20\d{2}[-/.年]\s*0?[1-9]|1[0-2][-/.月]\s*0?[1-9]|[12]\d|3[01]",
        r"20\d{2}-\d{2}-\d{2}",
        r"20\d{2}/\d{1,2}/\d{1,2}",
        r"20\d{2}\.\d{1,2}\.\d{1,2}",
        r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}(?:\s*[–-]\s*\d{1,2})?,?\s*20\d{2}",
        r"\d{1,2}\s*[–-]\s*\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+20\d{2}",
    ]
    for pat in patterns:
        for m in re.finditer(pat, html, re.IGNORECASE):
            s = re.sub(r"\s+", " ", m.group(0)).strip()
            if s not in found:
                found.append(s)
    return found[:20]


def check_hints(html: str, hints: list[str] | None) -> list[str]:
    if not hints:
        return []
    hit = []
    lower = html.lower()
    for h in hints:
        if h.lower() in lower:
            hit.append(h)
    return hit


def main() -> int:
    print("=== Exhibition update check ===")
    print(f"Time (UTC): {datetime.now(timezone.utc).isoformat()}")

    exhibitions = load_json()
    sources = load_sources()
    report_lines = [
        f"# Exhibition update report",
        f"",
        f"- Run at (UTC): `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}`",
        f"- Current records: **{len(exhibitions)}**",
        f"",
        f"## Source checks",
        f"",
    ]

    changed = False
    notes: list[str] = []

    for src in sources:
        sid = src.get("id", "?")
        name = src.get("name", sid)
        url = src.get("url")
        print(f"Checking: {name} ({url})")
        report_lines.append(f"### {name}")
        report_lines.append(f"- URL: {url}")

        if not url:
            report_lines.append("- Status: skip (no url)")
            report_lines.append("")
            continue

        html = fetch_text(url)
        if not html:
            report_lines.append("- Status: **fetch failed**")
            report_lines.append("")
            notes.append(f"{name}: 抓取失敗")
            continue

        # 去掉 script/style 減少雜訊
        soup = BeautifulSoup(html, "lxml")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = soup.get_text(" ", strip=True)
        # 保留部分原始 html 給 date_hints
        raw_sample = html[:200000]

        dates = extract_dates(text)
        hints_hit = check_hints(raw_sample + " " + text, src.get("date_hints"))

        report_lines.append(f"- Status: ok")
        report_lines.append(f"- Sample dates found: {', '.join(dates[:8]) if dates else '(none)'}")
        if hints_hit:
            report_lines.append(f"- Known date hints matched: {', '.join(hints_hit)}")
        else:
            report_lines.append(f"- Known date hints matched: (none) ← 可能改版或日期尚未公布")
            notes.append(f"{name}: 未匹配到預期日期提示，建議人工檢查")

        report_lines.append("")

    # 更新 JSON 的 meta 時間戳（可選）
    # 這裡不自動改動既有展覽日期，避免誤判；只產生報告 + 觸發人工 review
    # 若你希望「hints 有匹配就標記 last_checked」，可在此擴充

    report_lines.append("## Summary")
    report_lines.append("")
    if notes:
        report_lines.append("需要留意：")
        for n in notes:
            report_lines.append(f"- {n}")
        report_lines.append("")
        report_lines.append("建議：打開對應官網確認最新會期，必要時手動更新 `exhibitions.json`。")
    else:
        report_lines.append("所有來源的日期提示皆有匹配，目前看起來穩定。")

    report_lines.append("")
    report_lines.append("---")
    report_lines.append("*本報告由 `scripts/update_exhibitions.py` 自動產生。*")

    report_text = "\n".join(report_lines) + "\n"
    REPORT_PATH.write_text(report_text, encoding="utf-8")
    print(f"Report written to {REPORT_PATH}")

    # 為了讓 workflow 能判斷「有沒有值得 commit 的東西」
    # 我們永遠寫報告；JSON 本版採保守策略不自動覆寫日期
    # 若未來要自動寫入，在此設定 changed = True 並 save_json(...)

    # 標記：只要報告更新就視為有變更（方便 Actions commit 報告）
    changed = True

    if changed:
        print("Changes detected (report updated).")
        return 0
    print("No changes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
