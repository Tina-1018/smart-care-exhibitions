#!/usr/bin/env python3
"""
展覽資料自動更新腳本（供 GitHub Actions 使用）

功能：
1. 讀取現有 exhibitions.json 與 sources.yaml
2. 依 sources.yaml 抓取各官網，比對 date_hints 與日期區間
3. 若偵測到明確新日期區間或有成功檢查，自動更新對應展覽欄位與 lastChecked
4. 產生 update-report.md 並回傳 exit code 0，交由 workflow 決定是否 commit
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
import urllib3
import yaml
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TZ_TPE = timezone(timedelta(hours=8))


def resolve_paths() -> tuple[Path, Path, Path, Path]:
    """支援放在 scripts/ 或 repo 根目錄兩種擺放方式。"""
    here = Path(__file__).resolve()
    candidates_root = [here.parent.parent, here.parent]
    for root in candidates_root:
        if (root / "exhibitions.json").exists():
            src_cfg = (
                here.parent / "sources.yaml"
                if (here.parent / "sources.yaml").exists()
                else root / "sources.yaml"
            )
            return root, root / "exhibitions.json", src_cfg, root / "update-report.md"

    root = here.parent.parent if here.parent.name == "scripts" else here.parent
    src_cfg = (
        here.parent / "sources.yaml"
        if (here.parent / "sources.yaml").exists()
        else root / "sources.yaml"
    )
    return root, root / "exhibitions.json", src_cfg, root / "update-report.md"


ROOT, JSON_PATH, SOURCES_PATH, REPORT_PATH = resolve_paths()

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7,ja;q=0.6",
    "Connection": "keep-alive",
}

TIMEOUT = 25

MONTH_MAP = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

# 將來源 id 對應到 exhibitions.json 的 id 前綴或關鍵字
ID_MATCH_HINTS: dict[str, list[str]] = {
    "atlife": ["atlife"],
    "healthcare-plus": ["healthcare-plus"],
    "medical-taiwan": ["medical-taiwan"],
    "senior-health": ["senior-health"],
    "rehacare": ["rehacare"],
    "medica": ["medica"],
    "himss": ["himss"],
    "medical-japan": ["medical-japan"],
}


def build_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=2,
        backoff_factor=1.0,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "HEAD"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update(HEADERS)
    return session


def load_json() -> list[dict[str, Any]]:
    if not JSON_PATH.exists():
        return []
    with open(JSON_PATH, encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def save_json(data: list[dict[str, Any]]) -> None:
    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def load_sources() -> list[dict[str, Any]]:
    if not SOURCES_PATH.exists():
        print(f"  [WARN] 找不到 {SOURCES_PATH}，使用空來源清單", file=sys.stderr)
        return []
    with open(SOURCES_PATH, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    sources = cfg.get("sources", [])
    return sources if isinstance(sources, list) else []


def fetch_text(session: requests.Session, url: str) -> str | None:
    try:
        r = session.get(url, timeout=TIMEOUT, allow_redirects=True)
        r.raise_for_status()
        r.encoding = r.apparent_encoding or "utf-8"
        return r.text
    except requests.exceptions.SSLError:
        try:
            r = session.get(
                url, timeout=TIMEOUT, verify=False, allow_redirects=True
            )
            r.raise_for_status()
            r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except Exception as e:
            print(f"  [WARN] SSL/抓取失敗 {url}: {e}", file=sys.stderr)
            return None
    except Exception as e:
        print(f"  [WARN] 無法抓取 {url}: {e}", file=sys.stderr)
        return None


def extract_dates(html: str) -> list[str]:
    """從頁面文字抽出常見日期字串。"""
    found: list[str] = []
    patterns = [
        r"\b20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}\b",
        r"20\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日?",
        r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}(?:\s*(?:–|-|to)\s*\d{1,2})?,?\s*20\d{2}",
        r"\d{1,2}\s*(?:–|-|to)\s*\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+20\d{2}",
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
    hit: list[str] = []
    lower = html.lower()
    for h in hints:
        if str(h).lower() in lower:
            hit.append(str(h))
    return hit


def parse_date_range_from_text(text: str) -> tuple[str, str] | None:
    """
    嘗試從文字中解析明確的 YYYY-MM-DD 起始與結束日期（限 2026–2028 年合理展期內）。
    若無法明確判斷區間，回傳 None，避免誤改。
    """
    iso_matches = re.findall(r"\b(202[6-8])[-/.](\d{1,2})[-/.](\d{1,2})\b", text)
    valid_dates: list[str] = []
    for y_s, m_s, d_s in iso_matches:
        y, m, d = int(y_s), int(m_s), int(d_s)
        if 1 <= m <= 12 and 1 <= d <= 31:
            iso = f"{y:04d}-{m:02d}-{d:02d}"
            if iso not in valid_dates:
                valid_dates.append(iso)

    if len(valid_dates) >= 2:
        # 挑出最靠近的一組起迄日（通常展期為 1～10 天）
        for i in range(len(valid_dates) - 1):
            d1 = datetime.fromisoformat(valid_dates[i])
            d2 = datetime.fromisoformat(valid_dates[i + 1])
            diff = (d2 - d1).days
            if 0 <= diff <= 10:
                return valid_dates[i], valid_dates[i + 1]

    # 英文日期區間：例如 "15-18 September 2027" 或 "April 5-8, 2027"
    m1 = re.search(
        r"\b(\d{1,2})\s*(?:–|-|to)\s*(\d{1,2})\s+"
        r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(202[6-8])\b",
        text,
        re.IGNORECASE,
    )
    if m1:
        d_start, d_end = int(m1.group(1)), int(m1.group(2))
        month = MONTH_MAP[m1.group(3).lower()]
        year = int(m1.group(4))
        if 1 <= d_start <= 31 and 1 <= d_end <= 31 and d_start <= d_end:
            return (
                f"{year:04d}-{month:02d}-{d_start:02d}",
                f"{year:04d}-{month:02d}-{d_end:02d}",
            )

    m2 = re.search(
        r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+"
        r"(\d{1,2})\s*(?:–|-|to)\s*(\d{1,2}),?\s+(202[6-8])\b",
        text,
        re.IGNORECASE,
    )
    if m2:
        month = MONTH_MAP[m2.group(1).lower()]
        d_start, d_end = int(m2.group(2)), int(m2.group(3))
        year = int(m2.group(4))
        if 1 <= d_start <= 31 and 1 <= d_end <= 31 and d_start <= d_end:
            return (
                f"{year:04d}-{month:02d}-{d_start:02d}",
                f"{year:04d}-{month:02d}-{d_end:02d}",
            )

    return None


def find_matching_exhibitions(
    exhibitions: list[dict[str, Any]], source: dict[str, Any]
) -> list[dict[str, Any]]:
    sid = str(source.get("id", "")).lower()
    src_url = str(source.get("url", "")).lower()
    src_name = str(source.get("name", "")).lower()
    hints = [h.lower() for h in ID_MATCH_HINTS.get(sid, [])]

    matched: list[dict[str, Any]] = []
    for item in exhibitions:
        eid = str(item.get("id", "")).lower()
        i_url = str(item.get("url", "")).lower()
        i_name = str(item.get("name", "")).lower()

        if any(h in eid for h in hints) and sid:
            matched.append(item)
        elif src_url and i_url and (src_url in i_url or i_url in src_url):
            matched.append(item)
        elif sid and sid in eid:
            matched.append(item)
        elif src_name and src_name[:8] in i_name:
            matched.append(item)
    return matched


def main() -> int:
    now_tpe = datetime.now(TZ_TPE)
    now_utc = datetime.now(timezone.utc)
    today_str = now_tpe.strftime("%Y-%m-%d")

    print("=== Exhibition update check ===")
    print(f"Time (TPE): {now_tpe.isoformat()}")

    exhibitions = load_json()
    sources = load_sources()
    session = build_session()

    report_lines = [
        "# Exhibition update report",
        "",
        f"- Run at (TPE): `{now_tpe.strftime('%Y-%m-%d %H:%M')}`",
        f"- Run at (UTC): `{now_utc.strftime('%Y-%m-%d %H:%M')}`",
        f"- Current records: **{len(exhibitions)}**",
        "",
        "## Source checks",
        "",
    ]

    data_changed = False
    notes: list[str] = []
    auto_updates: list[str] = []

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

        html = fetch_text(session, url)
        if not html:
            report_lines.append("- Status: **fetch failed**")
            report_lines.append("")
            notes.append(f"{name}: 抓取失敗（保留既有資料）")
            continue

        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = soup.get_text(" ", strip=True)
        raw_sample = html[:200000]

        dates = extract_dates(text)
        hints_hit = check_hints(raw_sample + " " + text, src.get("date_hints"))
        parsed_range = parse_date_range_from_text(text)
        matched_items = find_matching_exhibitions(exhibitions, src)

        # 更新對應展覽的 lastChecked，若有明確新日期區間則同步更新 start / end / year
        for item in matched_items:
            if item.get("lastChecked") != today_str:
                item["lastChecked"] = today_str
                data_changed = True

            if parsed_range:
                new_start, new_end = parsed_range
                old_start = item.get("start")
                old_end = item.get("end")
                # 僅在偵測到同年度或明確展期更新時寫入，避免抓到其他展會日期誤改
                if (new_start != old_start or new_end != old_end) and hints_hit:
                    item["start"] = new_start
                    item["end"] = new_end
                    item["year"] = int(new_start[:4])
                    data_changed = True
                    msg = (
                        f"{item.get('name', item.get('id'))}: "
                        f"{old_start}～{old_end} → {new_start}～{new_end}"
                    )
                    auto_updates.append(msg)

        report_lines.append("- Status: ok")
        report_lines.append(
            f"- Sample dates found: {', '.join(dates[:8]) if dates else '(none)'}"
        )
        if hints_hit:
            report_lines.append(f"- Known date hints matched: {', '.join(hints_hit)}")
        else:
            report_lines.append(
                "- Known date hints matched: (none) ← 可能改版或日期尚未公布"
            )
            notes.append(f"{name}: 未匹配到預期日期提示，建議人工檢查")

        report_lines.append("")

    if data_changed:
        save_json(exhibitions)
        print(f"Updated {JSON_PATH}")

    report_lines.append("## Summary")
    report_lines.append("")
    if auto_updates:
        report_lines.append("已自動更新展期：")
        for u in auto_updates:
            report_lines.append(f"- {u}")
        report_lines.append("")

    if notes:
        report_lines.append("需要留意：")
        for n in notes:
            report_lines.append(f"- {n}")
        report_lines.append("")
        report_lines.append(
            "建議：打開對應官網確認最新會期，必要時手動更新 `exhibitions.json`。"
        )
    else:
        report_lines.append("所有來源的日期提示皆有匹配，目前看起來穩定。")

    report_lines.append("")
    report_lines.append("---")
    report_lines.append("*本報告由 `update_exhibitions.py` 自動產生。*")

    report_text = "\n".join(report_lines) + "\n"
    REPORT_PATH.write_text(report_text, encoding="utf-8")
    print(f"Report written to {REPORT_PATH}")
    print(f"data_changed={data_changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
