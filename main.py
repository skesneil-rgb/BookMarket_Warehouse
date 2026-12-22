# -*- coding: utf-8 -*-
"""
main.py — 跨市場書籍電商大數據分析倉儲系統（主程式入口）
==========================================================
支援命令列參數：
  --limit N     每個分類最多擷取 N 筆書籍（預設 50）
  --offline     離線重現模式，直接讀取 data/raw_books_cache.json 重建資料庫與圖表
  --search KEY  透過 SQLite3 參數化 LIKE 查詢書名或作者
"""

import argparse
import os
import sys

from crawler import (
    BooksComCrawler,
    BooksToScrapeCrawler,
    ExchangeRateClient,
    load_raw_cache,
    save_raw_cache,
)
from visualizer import BookVisualizer
from warehouse import BookDataWarehouse


def run_pipeline(limit_per_category: int = 50, offline: bool = False) -> None:
    """協調三大副程式完成 ETL、SQLite3 倉儲、多格式匯出與視覺化。"""
    print("=" * 64)
    print("  跨市場書籍電商大數據分析倉儲系統 (BookMarket Warehouse)")
    print("=" * 64)

    cache_path = os.path.join("data", "raw_books_cache.json")
    warehouse = BookDataWarehouse(db_path=os.path.join("data", "book_warehouse.db"), data_dir="data")
    visualizer = BookVisualizer(output_dir="output")

    if offline:
        print("[模式] 離線快取重現模式 (--offline)")
        cache_data = load_raw_cache(cache_path)
        exchange_rate = cache_data["exchange_rate"]
        raw_books = cache_data["books"]
        print(
            f"[匯率快取] {exchange_rate['base_currency']} -> {exchange_rate['target_currency']} "
            f"= {exchange_rate['rate']} ({exchange_rate.get('source', 'cache')})"
        )
    else:
        print(f"[模式] 即時全流程模式 (--limit {limit_per_category})")
        rate_client = ExchangeRateClient()
        exchange_rate = rate_client.fetch_rate(base="GBP", target="TWD")
        gbp_to_twd = float(exchange_rate["rate"])
        print(
            f"[匯率 API] {exchange_rate['base_currency']} -> {exchange_rate['target_currency']} "
            f"= {gbp_to_twd} ({exchange_rate['source']})"
        )

        # Strategy 設計模式：統一呼叫 BaseCrawler.fetch_books() 介面
        crawlers = [BooksComCrawler(), BooksToScrapeCrawler()]
        raw_books = []
        for crawler in crawlers:
            raw_books.extend(crawler.fetch_books(limit_per_category=limit_per_category, gbp_to_twd=gbp_to_twd))

        save_raw_cache(raw_books, exchange_rate, cache_path=cache_path)

    # Pandas 五道資料清洗與特徵工程
    df_cleaned, clean_stats = warehouse.clean_and_transform(raw_books)

    # SQLite3 星狀架構資料庫建置與寫入
    warehouse.save_to_sqlite(df_cleaned, exchange_rate)

    # 執行 4 組 SQL JOIN / GROUP BY / HAVING 聚合查詢
    sql_results = warehouse.run_sql_analytics()

    # 計算統計彙總與多格式匯出（CSV / JSON / XML）
    summary = warehouse.build_summary(df_cleaned, clean_stats, exchange_rate, sql_results)
    warehouse.export_all_formats(df_cleaned, summary)

    # 輸出核心統計摘要至終端機
    ms = summary["market_summary"]
    print("\n--- 跨市場核心統計摘要 ---")
    print(
        f"台灣中文書市：{ms['tw_count']} 本 | 均價 NT$ {ms['tw_avg_price_twd']} | "
        f"中位數 NT$ {ms['tw_median_price_twd']} | 平均折數 {ms['tw_avg_discount_pct']} 折"
    )
    print(
        f"國際英文書市：{ms['intl_count']} 本 | 均價 NT$ {ms['intl_avg_price_twd']} | "
        f"中位數 NT$ {ms['intl_median_price_twd']} | 均價比 {ms['overall_price_ratio']} 倍"
    )

    # 產生 5 張靜態圖表與 1 份 Plotly 互動式儀表板
    visualizer.generate_all(df_cleaned, exchange_rate)
    print("\n[完成] 全流程執行結束！")


def run_search(keyword: str) -> None:
    """執行 SQLite 關鍵字檢索並格式化輸出結果。"""
    db_path = os.path.join("data", "book_warehouse.db")
    if not os.path.exists(db_path):
        print(f"[錯誤] 找不到資料庫 {db_path}，請先執行 `python main.py --limit 50`。")
        sys.exit(1)

    warehouse = BookDataWarehouse(db_path=db_path, data_dir="data")
    results = warehouse.search_books(keyword)
    print(f"\n【SQLite 關鍵字查詢結果】關鍵字：「{keyword}」（共 {len(results)} 筆）")
    for idx, row in results.iterrows():
        print(
            f"  {idx + 1}. [{row['category']} #{row['rank']}] {row['title']} | "
            f"{row['author']} | {row['sale_price_twd']:.0f} 元 ({row['discount_pct']:.0f} 折)"
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="跨市場書籍電商大數據分析倉儲系統 (BookMarket Warehouse)"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=50,
        help="每個書籍分類最多擷取筆數（預設：50）",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="離線重現模式：直接由 data/raw_books_cache.json 重建資料庫與全部圖表",
    )
    parser.add_argument(
        "--search",
        type=str,
        default=None,
        help="透過 SQLite3 檢索包含關鍵字的書名或作者",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.search:
        run_search(args.search)
    else:
        run_pipeline(limit_per_category=args.limit, offline=args.offline)
