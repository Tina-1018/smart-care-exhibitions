# 部署到 GitHub（自動更新版）

本資料夾可直接推上 GitHub，開啟 **GitHub Pages** 後即為公開網站；**GitHub Actions** 每週自動檢查展會官網並更新「最後更新時間」與報告。

## 一鍵部署步驟

1. 在 GitHub 建立新 Repository（建議 Public）
2. 把本資料夾**全部檔案**推到 repo **根目錄**（不要多一層 exhibition-site）
3. 開啟 Pages：
   - Settings → Pages → Source：Deploy from a branch
   - Branch：`main` / root → Save
4. 開啟 Actions：
   - 第一次進 Actions 分頁若被停用，按 Enable
   - 選「Update Exhibition Data」→ Run workflow 手動測一次
5. 幾分鐘後網站會出現在：
   `https://你的帳號.github.io/你的repo名/`

## 自動更新會做什麼？

| 項目 | 說明 |
|------|------|
| 排程 | 每週日 02:00 UTC（台灣約上午 10:00） |
| 手動 | Actions → Update Exhibition Data → Run workflow |
| 檢查 | 抓取 `scripts/sources.yaml` 列出的官網，比對日期提示 |
| 報告 | 寫入 `update-report.md` |
| 時間戳 | 更新 `meta.json`（首頁右上角會顯示） |
| 提交 | 有變更就自動 commit + push |

> 目前採**安全策略**：不會自動改掉 `exhibitions.json` 裡的會期，避免官網改版導致誤寫。若報告顯示異常，請人工確認後再改 JSON。

## 檔案說明

```
.
├── index.html                 # 網站前端
├── exhibitions.json           # 展覽資料庫（手動維護為主）
├── meta.json                  # 最後更新時間（Actions 自動寫）
├── update-report.md           # 每次檢查報告
├── SETUP-GITHUB-ACTIONS.md    # 本說明
├── .github/workflows/
│   └── update-exhibitions.yml
└── scripts/
    ├── requirements.txt
    ├── sources.yaml           # 要監控的官網清單
    └── update_exhibitions.py
```

## 新增／修改展覽

1. 編輯 `exhibitions.json` 新增一筆
2. （建議）在 `scripts/sources.yaml` 加上對應官網，方便之後自動檢查
3. commit + push 即可，Pages 會自動刷新

## 注意

- 部分官網有反爬，Actions 的雲端 IP 可能被擋，報告會顯示 fetch failed，屬正常。
- 僅彙整公開資訊，請遵守各站使用條款。
