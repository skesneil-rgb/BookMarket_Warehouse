# 跨市場書籍電商大數據分析倉儲系統（BookMarket Warehouse）

國立高雄科技大學「大數據資料倉儲」期末專題程式碼還原版，完整符合專題規範：**1 主程式 + 3 副程式架構**、函式（`function`）、`lambda` 運算式、類別（`class`）、Strategy / Repository 設計模式、SQLite3 星狀架構與多格式匯出。

## 專案結構

```text
大數據報告/
├── main.py            # 主程式入口（含 if __name__ == "__main__": 與 argparse）
├── crawler.py         # 副程式 1：Strategy 模式爬蟲（博客來 BS4、國際書城 XPath、匯率 API）
├── warehouse.py       # 副程式 2：Repository 模式（Pandas 清洗、SQLite3 星狀倉儲、CSV/JSON/XML）
├── visualizer.py      # 副程式 3：BookVisualizer（5 張 Matplotlib/Seaborn PNG + Plotly HTML）
├── requirements.txt   # Python 相依套件清單
└── README.md          # 專案說明與測試驗證文件
```

## 環境建置與操作指令

```bash
# 步驟 1：安裝所需 Python 套件
pip install -r requirements.txt

# 步驟 2：執行完整即時爬蟲、清洗、SQLite3 入庫與視覺化產出
python main.py --limit 50

# 步驟 3：離線重現驗證（不連網，直接由快取重建資料庫與全部圖表）
python main.py --offline

# 步驟 4：透過 SQLite3 即時檢索特定書名或作者
python main.py --search "Python"
```

## 輸出檔案

執行完成後將自動建立以下輸出：

- `data/raw_books_cache.json`：原始爬取資料離線快取備份
- `data/book_warehouse.db`：SQLite3 星狀結構資料庫（`books`、`dim_categories`、`exchange_rates`）
- `data/books_cleaned.csv`：清洗後書目明細（UTF-8-SIG 編碼，Excel 直接開啟不亂碼）
- `data/analysis_summary.json`：跨市場彙總統計、價差倍數與相關係數
- `data/books_summary.xml`：結構化 XML 彙總報表
- `output/01_avg_price_comparison.png` ~ `output/05_price_tier_and_top_authors.png`：5 張 300 DPI 統計圖表
- `output/06_interactive_dashboard.html`：Plotly 2×2 互動式儀表板
