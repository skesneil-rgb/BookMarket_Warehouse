# GitHub 五人協作分工與操作指南（第六組）

本文件列出本組 5 位成員的 GitHub 分工、對應分支（Branch）、提交訊息建議與操作指令，供繳交「GitHub 共同開發」加分項目與更新書面報告表 8.1 / 8.2 使用。

---

## 一、五人工作分配與 GitHub 分支對照表（供更新報告表 8.2）

| 編號 | GitHub 帳號 | 負責分支（Branch） | 負責檔案 / 模組 | 具體貢獻說明 | 貢獻度 |
| --- | --- | --- | --- | --- | --- |
| 1 | `skesneil-rgb` | `feat/main-cli` | `main.py`、`requirements.txt` | 專題規劃、主程式入口（`if __name__ == "__main__":`）、`argparse` 命令列參數（`--limit` / `--offline` / `--search`）整合與 TC-01～TC-04 測試驗證 | 20% |
| 2 | `c114156232-cloud` | `feat/crawler-tw` | `crawler.py`（博客來模組） | 實作 `BaseCrawler` 抽象基底類別（Strategy 模式）、台灣博客來 BeautifulSoup + Regex 爬蟲、`robots.txt` 檢查與 HTTP 403/429 指數退避重試機制 | 20% |
| 3 | `c114156213-design` | `feat/crawler-intl-api` | `crawler.py`（國際書城 & API） | 實作國際英文書城 `BooksToScrapeCrawler`（lxml XPath + 自動分頁偵測）、`ExchangeRateClient` 即時匯率 API、MD5 指紋去重函式與 JSON 離線快取備份 | 20% |
| 4 | `oscar2006oscar2006-hash` | `feat/warehouse-sql` | `warehouse.py` | 實作 `BookDataWarehouse`（Repository 模式）、Pandas 五道資料清洗與 `lambda` 特徵工程、SQLite3 星狀架構（3 表 + 索引）、4 組 SQL 查詢與 CSV/JSON/XML 匯出 | 20% |
| 5 | `c114156230` | `feat/visualizer-docs` | `visualizer.py`、`README.md` | 實作 `BookVisualizer` 類別、繁體中文字型自動偵測、5 張 Matplotlib/Seaborn 300 DPI 靜態圖表、Plotly 2×2 互動式儀表板與專案說明文件整合 | 20% |

---

## 二、GitHub 協作操作步驟（真實 Commit / Branch / PR 流程）

### 步驟 1：由組長（`skesneil-rgb`）建立 GitHub Repository 並邀請組員
1. 到 GitHub 新增一個公開（或私人）Repository，例如：`BookMarket_Warehouse`。
2. 進入 Repo 的 **Settings → Collaborators → Add people**，依序邀請其他 4 位組員：
   - `c114156232-cloud`
   - `c114156213-design`
   - `oscar2006oscar2006-hash`
   - `c114156230`
3. 其他 4 位組員到信箱或 GitHub 通知按下 **Accept invitation**。

### 步驟 2：組長推送初始版本到 `main`
```bash
git branch -M main
git remote add origin https://github.com/skesneil-rgb/BookMarket_Warehouse.git
git add .gitignore README.md requirements.txt
git commit -m "chore: initialize repository structure and docs"
git push -u origin main
```

### 步驟 3：各組員在自己的電腦拉下專案、開分支、提交並 Push

> 每位組員先執行：
> ```bash
> git clone https://github.com/skesneil-rgb/BookMarket_Warehouse.git
> cd BookMarket_Warehouse
> ```

#### 組員 1：`skesneil-rgb`
```bash
git checkout -b feat/main-cli
# 確認或更新 main.py 與 requirements.txt
git add main.py requirements.txt
git commit -m "feat(main): implement CLI entry point and pipeline orchestration"
git push -u origin feat/main-cli
```

#### 組員 2：`c114156232-cloud`
```bash
git checkout -b feat/crawler-tw
# 確認或更新 crawler.py（BaseCrawler / BooksComCrawler / safe_http_get / check_robots_txt）
git add crawler.py
git commit -m "feat(crawler): add Books.com.tw crawler with robots check and 403 retry"
git push -u origin feat/crawler-tw
```

#### 組員 3：`c114156213-design`
```bash
git checkout -b feat/crawler-intl-api
# 確認或更新 crawler.py（BooksToScrapeCrawler / ExchangeRateClient / cache）
git add crawler.py
git commit -m "feat(crawler): add BooksToScrape XPath crawler and exchange rate API client"
git push -u origin feat/crawler-intl-api
```

#### 組員 4：`oscar2006oscar2006-hash`
```bash
git checkout -b feat/warehouse-sql
# 確認或更新 warehouse.py
git add warehouse.py
git commit -m "feat(warehouse): implement Pandas cleaning, SQLite star schema and exports"
git push -u origin feat/warehouse-sql
```

#### 組員 5：`c114156230`
```bash
git checkout -b feat/visualizer-docs
# 確認或更新 visualizer.py 與 README.md
git add visualizer.py README.md
git commit -m "feat(visualizer): add 5 static charts, Plotly dashboard and README"
git push -u origin feat/visualizer-docs
```

### 步驟 4：建立 Pull Request（PR）並合併至 `main`
每位組員 Push 後，到 GitHub 頁面點擊 **Compare & pull request** → 填寫簡短說明 → 由另一位組員 **Review & Merge pull request**。

完成後，截圖以下兩個畫面放入書面報告 **表 8.1（GitHub 協作佐證）**：
1. GitHub **Commits** 頁面（顯示 5 位不同帳號的提交紀錄）
2. GitHub **Insights → Network** 或 **Pull requests (Closed)** 頁面（顯示分支合併歷程）
