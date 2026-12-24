# -*- coding: utf-8 -*-
"""
warehouse.py - 資料清洗、SQLite3 星狀倉儲與多格式儲存模組 (副程式 2)
==============================================================================
負責人員：智慧商務系 曾仕杰 (C114156230)
開發分支：docs/warehouse-notes
架構設計：Repository 設計模式 (BookDataWarehouse)

【模組核心職責】
本模組負責接收爬蟲端 (crawler.py) 收集之原始跨市場書籍資料，執行五道
Pandas 清洗與特徵工程管線，寫入 SQLite3 星狀架構資料倉儲，並提供聚合查詢、
關鍵字檢索及多格式匯出功能，作為 visualizer.py 視覺化模組之資料來源。

【核心功能涵蓋】
1. Pandas 五道資料清洗與特徵工程管線：
   - MD5 指紋去重 (drop_duplicates(subset=['book_hash']))
   - 型別強制轉換 (pd.to_numeric(..., errors='coerce'))
   - 智慧缺失值處理 (作者補「未知作者」、價格採組中位數、無星等保留 NaN 並建 has_rating 標記)
   - lambda 衍生特徵計算 (price_tier / savings_twd / discount_pct / title_length)
   - 維度表 Merge 整合 (pd.merge(..., how='left'))
2. SQLite3 星狀架構 (Star Schema) 資料倉儲 (data/book_warehouse.db)：
   - 事實表：books (PRIMARY KEY book_hash + 複合索引 market, category, sale_price_twd)
   - 維度表：dim_categories
   - 匯率表：exchange_rates
3. 4 組 SQL JOIN / GROUP BY / HAVING 聚合查詢並載入 Pandas DataFrame
4. 參數化 SQL LIKE 關鍵字檢索 (search_books)
5. 多格式同步匯出：CSV (UTF-8-SIG) / JSON / XML (ElementTree)

【備註】
- 此次提交僅補充模組職責、分工資訊與架構文件說明，未更動任何資料清洗、SQLite 寫入與價格帶分級邏輯。
==============================================================================
"""

import json
import os
import sqlite3
from typing import Any, Dict, List, Tuple
import xml.etree.ElementTree as ET
from xml.dom import minidom

import numpy as np
import pandas as pd

from crawler import CATEGORY_CONFIG


class BookDataWarehouse:
    """資料倉儲存取層（Repository 設計模式）。"""

    def __init__(
        self,
        db_path: str = os.path.join("data", "book_warehouse.db"),
        data_dir: str = "data",
    ):
        self.db_path = db_path
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
        self.dim_categories_df = pd.DataFrame(
            [
                {
                    "category": cfg["category"],
                    "category_en": cfg["category_en"],
                    "books_com_url": cfg["books_com_url"],
                    "toscrape_slug": cfg["toscrape_slug"],
                }
                for cfg in CATEGORY_CONFIG
            ]
        )

    @staticmethod
    def _classify_price_tier(price: float) -> str:
        """價格帶分級邏輯。"""
        if pd.isna(price):
            return "未知"
        if price < 350:
            return "平價 (<350元)"
        if price < 700:
            return "中價 (350-699元)"
        if price < 1500:
            return "中高價 (700-1499元)"
        return "高價 (>=1500元)"

    def clean_and_transform(self, raw_books: List[Dict[str, Any]]) -> Tuple[pd.DataFrame, Dict[str, int]]:
        """執行五道 Pandas 資料清洗與特徵工程管線。"""
        raw_count = len(raw_books)
        df = pd.DataFrame(raw_books)
        if df.empty:
            return df, {"raw_count": 0, "dedup_removed": 0, "cleaned_count": 0}

        # 1. MD5 雜湊指紋去重
        df = df.drop_duplicates(subset=["book_hash"], keep="first").copy()
        dedup_removed = raw_count - len(df)

        # 2. 型別強制轉換
        numeric_cols = [
            "rank",
            "raw_price",
            "original_price_twd",
            "sale_price_twd",
            "discount_rate",
            "rating",
        ]
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")

        # 3. 智慧缺失值處理
        df["author"] = df["author"].fillna("未知作者").replace("", "未知作者")

        # 價格缺失採同市場同分類之中位數分組填補（使用 lambda）
        df["sale_price_twd"] = df.groupby(["market", "category"])["sale_price_twd"].transform(
            lambda s: s.fillna(s.median())
        )
        df["original_price_twd"] = df.groupby(["market", "category"])["original_price_twd"].transform(
            lambda s: s.fillna(s.median())
        )
        df["discount_rate"] = df["discount_rate"].fillna(100.0)

        # 博客來無星等評分，刻意保留空值並建立 has_rating 旗標（0/1）
        df["has_rating"] = df["rating"].notna().astype(int)

        # 4. Lambda 衍生特徵計算
        df["price_tier"] = df["sale_price_twd"].apply(lambda p: self._classify_price_tier(p))
        df["savings_twd"] = df.apply(
            lambda r: round(max(float(r["original_price_twd"]) - float(r["sale_price_twd"]), 0.0), 2)
            if pd.notna(r["original_price_twd"]) and pd.notna(r["sale_price_twd"])
            else 0.0,
            axis=1,
        )
        df["discount_pct"] = df["discount_rate"].apply(lambda d: round(float(d), 2) if pd.notna(d) else 100.0)
        df["title_length"] = df["title"].astype(str).apply(lambda t: len(t.strip()))

        # 5. 維度表 Merge 整合（補齊 category_en）
        df = pd.merge(
            df,
            self.dim_categories_df[["category", "category_en"]],
            on="category",
            how="left",
        )

        # 移除價格仍為空值的異常紀錄
        df = df.dropna(subset=["sale_price_twd"]).reset_index(drop=True)

        stats = {
            "raw_count": raw_count,
            "dedup_removed": dedup_removed,
            "cleaned_count": len(df),
            "missing_rating_count": int((df["has_rating"] == 0).sum()),
        }
        print(
            f"[清洗完成] 原始 {raw_count} 筆 → 移除重複 {dedup_removed} 筆 → "
            f"保留有效 {len(df)} 筆（無星等旗標 {stats['missing_rating_count']} 筆）"
        )
        return df, stats

    def save_to_sqlite(self, df: pd.DataFrame, exchange_rate: Dict[str, Any]) -> None:
        """建立星狀結構 SQLite3 資料庫（books / dim_categories / exchange_rates）與索引。"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            # 建立維度表 dim_categories
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS dim_categories (
                    category TEXT PRIMARY KEY,
                    category_en TEXT,
                    books_com_url TEXT,
                    toscrape_slug TEXT
                )
                """
            )

            # 建立匯率紀錄表 exchange_rates
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS exchange_rates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    base_currency TEXT NOT NULL,
                    target_currency TEXT NOT NULL,
                    rate REAL NOT NULL,
                    updated_at TEXT,
                    source TEXT
                )
                """
            )

            # 建立事實表 books
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS books (
                    book_hash TEXT PRIMARY KEY,
                    source TEXT,
                    market TEXT,
                    category TEXT,
                    category_en TEXT,
                    rank INTEGER,
                    product_id TEXT,
                    title TEXT,
                    author TEXT,
                    currency TEXT,
                    raw_price REAL,
                    original_price_twd REAL,
                    sale_price_twd REAL,
                    discount_rate REAL,
                    discount_pct REAL,
                    savings_twd REAL,
                    price_tier TEXT,
                    rating REAL,
                    has_rating INTEGER,
                    title_length INTEGER,
                    stock_status TEXT,
                    url TEXT,
                    FOREIGN KEY (category) REFERENCES dim_categories(category)
                )
                """
            )

            # 建立複合索引以提升查詢效能
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_books_market_cat_price "
                "ON books (market, category, sale_price_twd)"
            )

            # 寫入維度表（覆寫更新）
            self.dim_categories_df.to_sql("dim_categories", conn, if_exists="replace", index=False)

            # 寫入匯率紀錄表
            cursor.execute(
                """
                INSERT INTO exchange_rates (base_currency, target_currency, rate, updated_at, source)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    exchange_rate.get("base_currency", "GBP"),
                    exchange_rate.get("target_currency", "TWD"),
                    float(exchange_rate.get("rate", 42.9087)),
                    exchange_rate.get("updated_at", ""),
                    exchange_rate.get("source", ""),
                ),
            )

            # 寫入事實表（先清空再批次寫入，確保離線重現結果一致）
            cursor.execute("DELETE FROM books")
            cols = [
                "book_hash", "source", "market", "category", "category_en",
                "rank", "product_id", "title", "author", "currency",
                "raw_price", "original_price_twd", "sale_price_twd",
                "discount_rate", "discount_pct", "savings_twd", "price_tier",
                "rating", "has_rating", "title_length", "stock_status", "url",
            ]
            df[cols].to_sql("books", conn, if_exists="append", index=False)
            conn.commit()

        print(f"[SQLite3] 已成功建立並寫入 {len(df)} 筆去重後資料至 {self.db_path}")

    def run_sql_analytics(self) -> Dict[str, pd.DataFrame]:
        """執行 4 組跨表 JOIN / GROUP BY / HAVING 聚合查詢並透過 Pandas 載入。"""
        queries = {
            # Q1: 跨市場整體核心指標
            "market_overview": """
                SELECT
                    market,
                    COUNT(*) AS book_count,
                    ROUND(AVG(sale_price_twd), 2) AS avg_price_twd,
                    ROUND(MIN(sale_price_twd), 2) AS min_price_twd,
                    ROUND(MAX(sale_price_twd), 2) AS max_price_twd,
                    ROUND(AVG(discount_pct), 2) AS avg_discount_pct,
                    ROUND(AVG(savings_twd), 2) AS avg_savings_twd
                FROM books
                GROUP BY market
                ORDER BY avg_price_twd ASC;
            """,
            # Q2: 跨表 JOIN 市場 × 分類統計
            "market_category_join": """
                SELECT
                    b.market,
                    b.category,
                    d.category_en,
                    COUNT(*) AS book_count,
                    ROUND(AVG(b.sale_price_twd), 1) AS avg_price_twd,
                    ROUND(MIN(b.sale_price_twd), 1) AS min_price_twd,
                    ROUND(MAX(b.sale_price_twd), 1) AS max_price_twd,
                    ROUND(AVG(b.discount_pct), 1) AS avg_discount_pct
                FROM books b
                LEFT JOIN dim_categories d ON b.category = d.category
                GROUP BY b.market, b.category, d.category_en
                ORDER BY b.category, b.market;
            """,
            # Q3: 台灣暢銷榜上榜次數最多作者（GROUP BY + HAVING）
            "top_tw_authors": """
                SELECT
                    author,
                    COUNT(*) AS book_count,
                    MIN(rank) AS best_rank,
                    ROUND(AVG(sale_price_twd), 1) AS avg_price_twd
                FROM books
                WHERE market = '台灣中文書市' AND author != '未知作者'
                GROUP BY author
                HAVING COUNT(*) >= 2
                ORDER BY book_count DESC, best_rank ASC
                LIMIT 10;
            """,
            # Q4: 國際書城星等評分統計
            "intl_rating_stats": """
                SELECT
                    CAST(rating AS INTEGER) AS star_rating,
                    COUNT(*) AS book_count,
                    ROUND(AVG(sale_price_twd), 1) AS avg_price_twd,
                    ROUND(AVG(raw_price), 2) AS avg_price_gbp
                FROM books
                WHERE market = '國際英文書市' AND has_rating = 1
                GROUP BY CAST(rating AS INTEGER)
                ORDER BY star_rating ASC;
            """,
        }

        results: Dict[str, pd.DataFrame] = {}
        with sqlite3.connect(self.db_path) as conn:
            for name, sql in queries.items():
                results[name] = pd.read_sql_query(sql, conn)
        return results

    def search_books(self, keyword: str) -> pd.DataFrame:
        """透過 SQLite 參數化 LIKE 查詢即時檢索書名或作者。"""
        sql = """
            SELECT market, category, rank, title, author, sale_price_twd, discount_pct, rating, url
            FROM books
            WHERE title LIKE ? OR author LIKE ?
            ORDER BY market, category, rank ASC
        """
        pattern = f"%{keyword}%"
        with sqlite3.connect(self.db_path) as conn:
            return pd.read_sql_query(sql, conn, params=(pattern, pattern))

    def build_summary(
        self,
        df: pd.DataFrame,
        clean_stats: Dict[str, int],
        exchange_rate: Dict[str, Any],
        sql_results: Dict[str, pd.DataFrame],
    ) -> Dict[str, Any]:
        """計算跨市場比較、價差倍數與相關係數彙總。"""
        tw_df = df[df["market"] == "台灣中文書市"]
        intl_df = df[df["market"] == "國際英文書市"]

        # 分類價差倍數計算
        cat_ratios: List[Dict[str, Any]] = []
        for cat in sorted(df["category"].unique()):
            tw_avg = float(tw_df[tw_df["category"] == cat]["sale_price_twd"].mean()) if not tw_df.empty else np.nan
            intl_avg = float(intl_df[intl_df["category"] == cat]["sale_price_twd"].mean()) if not intl_df.empty else np.nan
            ratio = round(intl_avg / tw_avg, 2) if tw_avg and not np.isnan(tw_avg) and not np.isnan(intl_avg) else None
            cat_ratios.append(
                {
                    "category": cat,
                    "tw_avg_twd": round(tw_avg, 1) if not np.isnan(tw_avg) else None,
                    "intl_avg_twd": round(intl_avg, 1) if not np.isnan(intl_avg) else None,
                    "price_ratio": ratio,
                }
            )

        # 相關係數計算
        correlations = {
            "tw_rank_vs_price": round(float(tw_df["rank"].corr(tw_df["sale_price_twd"])), 4) if len(tw_df) > 2 else None,
            "tw_rank_vs_discount": round(float(tw_df["rank"].corr(tw_df["discount_pct"])), 4) if len(tw_df) > 2 else None,
            "intl_rating_vs_price": round(float(intl_df["rating"].corr(intl_df["sale_price_twd"])), 4) if len(intl_df.dropna(subset=["rating"])) > 2 else None,
        }

        tw_mean = round(float(tw_df["sale_price_twd"].mean()), 2) if not tw_df.empty else 0.0
        intl_mean = round(float(intl_df["sale_price_twd"].mean()), 2) if not intl_df.empty else 0.0

        return {
            "exchange_rate": exchange_rate,
            "cleaning_stats": clean_stats,
            "market_summary": {
                "tw_count": int(len(tw_df)),
                "tw_avg_price_twd": tw_mean,
                "tw_median_price_twd": round(float(tw_df["sale_price_twd"].median()), 2) if not tw_df.empty else 0.0,
                "tw_std_price_twd": round(float(tw_df["sale_price_twd"].std()), 2) if len(tw_df) > 1 else 0.0,
                "tw_avg_discount_pct": round(float(tw_df["discount_pct"].mean()), 2) if not tw_df.empty else 0.0,
                "tw_avg_savings_twd": round(float(tw_df["savings_twd"].mean()), 2) if not tw_df.empty else 0.0,
                "intl_count": int(len(intl_df)),
                "intl_avg_price_twd": intl_mean,
                "intl_median_price_twd": round(float(intl_df["sale_price_twd"].median()), 2) if not intl_df.empty else 0.0,
                "intl_std_price_twd": round(float(intl_df["sale_price_twd"].std()), 2) if len(intl_df) > 1 else 0.0,
                "overall_price_ratio": round(intl_mean / tw_mean, 2) if tw_mean > 0 else None,
            },
            "category_price_ratios": cat_ratios,
            "correlations": correlations,
            "top_tw_authors": sql_results.get("top_tw_authors", pd.DataFrame()).to_dict(orient="records"),
        }

    def export_all_formats(self, df: pd.DataFrame, summary: Dict[str, Any]) -> None:
        """同步匯出 CSV (UTF-8-SIG)、JSON 與 XML (ElementTree) 三種標準格式。"""
        # 1. CSV (UTF-8-SIG，Excel 開啟繁體中文不亂碼)
        csv_path = os.path.join(self.data_dir, "books_cleaned.csv")
        df.to_csv(csv_path, index=False, encoding="utf-8-sig")

        # 2. JSON
        json_path = os.path.join(self.data_dir, "analysis_summary.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)

        # 3. XML (使用 Python 標準庫 xml.etree.ElementTree 產生具縮排與宣告頭之結構化 XML)
        xml_path = os.path.join(self.data_dir, "books_summary.xml")
        root = ET.Element("BookMarketWarehouseReport")

        rate_el = ET.SubElement(root, "ExchangeRate")
        for k, v in summary["exchange_rate"].items():
            child = ET.SubElement(rate_el, k)
            child.text = str(v)

        market_el = ET.SubElement(root, "MarketSummary")
        for k, v in summary["market_summary"].items():
            child = ET.SubElement(market_el, k)
            child.text = str(v)

        cats_el = ET.SubElement(root, "CategoryPriceRatios")
        for item in summary["category_price_ratios"]:
            cat_el = ET.SubElement(cats_el, "Category")
            for k, v in item.items():
                child = ET.SubElement(cat_el, k)
                child.text = str(v)

        corr_el = ET.SubElement(root, "Correlations")
        for k, v in summary["correlations"].items():
            child = ET.SubElement(corr_el, k)
            child.text = str(v)

        rough_xml = ET.tostring(root, encoding="utf-8")
        pretty_xml = minidom.parseString(rough_xml).toprettyxml(indent="  ", encoding="utf-8")
        with open(xml_path, "wb") as f:
            f.write(pretty_xml)

        print(f"[多格式匯出] 已輸出 {csv_path}、{json_path} 與 {xml_path}")
