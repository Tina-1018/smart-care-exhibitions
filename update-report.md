# Exhibition update report

- Run at (UTC): `2026-12-12 06:52`
- Current records: **16**

## Source checks

### ATLife 臺灣輔具暨長期照護大展
- URL: https://www.chanchao.com.tw/ATLife/
- Status: ok
- Sample dates found: 20, 27, 12, 26, 21, 28, 10, 2026-1
- Known date hints matched: 2027/5/13, 5/13

### 台灣醫療科技展 Healthcare+ Expo
- URL: https://expo.taiwan-healthcare.org/
- Status: **fetch failed**

### Medical Taiwan 台灣國際醫療暨健康照護展
- URL: https://www.medicaltaiwan.com.tw/
- Status: ok
- Sample dates found: 20, 26, 27, 10, 2026/1, 24, 2026/09, 30
- Known date hints matched: (none) ← 可能改版或日期尚未公布

### 高齡健康產業博覽會
- URL: https://www.taiwan-healthcare.org/hats/
- Status: **fetch failed**

### REHACARE
- URL: https://www.rehacare.com/en/
- Status: **fetch failed**

### MEDICA
- URL: https://www.medica.de/
- Status: ok
- Sample dates found: 20, 26, 15, 18, 27, 12.2, 11.2, 19
- Known date hints matched: (none) ← 可能改版或日期尚未公布

### HIMSS Global Health Conference
- URL: https://www.himss.org/
- Status: **fetch failed**

### Medical Japan
- URL: https://www.medical-jpn.jp/
- Status: ok
- Sample dates found: 2027年05, 26, 2027年5, 2027年9, 2027年09, 29, 12, 12/1
- Known date hints matched: 2027年5月26日, 2027-05-26

## Summary

需要留意：
- 台灣醫療科技展 Healthcare+ Expo: 抓取失敗
- Medical Taiwan 台灣國際醫療暨健康照護展: 未匹配到預期日期提示，建議人工檢查
- 高齡健康產業博覽會: 抓取失敗
- REHACARE: 抓取失敗
- MEDICA: 未匹配到預期日期提示，建議人工檢查
- HIMSS Global Health Conference: 抓取失敗

建議：打開對應官網確認最新會期，必要時手動更新 `exhibitions.json`。

---
*本報告由 `scripts/update_exhibitions.py` 自動產生。*
