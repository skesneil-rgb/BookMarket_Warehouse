# -*- coding: utf-8 -*-
"""
crawler.py — 多來源異質資料擷取模組（副程式 1）
=================================================
架構設計：Strategy 設計模式（BaseCrawler 抽象基底類別）
支援來源：
  1. 台灣博客來暢銷榜（books.com.tw）— Requests + BeautifulSoup (CSS Selector) + Regex
  2. 國際英文書城（books.toscrape.com）— Requests + lxml (XPath) + Regex（支援自動分頁）
  3. 國際即時匯率開放 API（open.er-api.com）— Requests + JSON

內建機制：
  - robots.txt 檢查與 Disallow 規則統計（check_robots_txt）
  - 友善延遲 2.0 秒 + 指數退避重試（HTTP 403 / 429，safe_http_get）
  - SSL verify=True 優先，憑證異常時優雅降級重試
  - hashlib MD5 書目唯一指紋去重（compute_book_hash）
  - 本地 JSON 快取備份（data/raw_books_cache.json）
"""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import hashlib
import json
import os
import random
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from lxml import html as lxml_html
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# 預設標準瀏覽器請求標頭
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
    "Connection": "keep-alive",
}

# 五大共通書籍分類對照表（與 warehouse.py dim_categories 一致）
CATEGORY_CONFIG: List[Dict[str, str]] = [
    {
        "category": "文學小說",
        "category_en": "Fiction",
        "books_com_url": "https://www.books.com.tw/web/sys_saletopb/books/01/",
        "toscrape_slug": "fiction_10",
    },
    {
        "category": "商業理財",
        "category_en": "Business",
        "books_com_url": "https://www.books.com.tw/web/sys_saletopb/books/02/",
        "toscrape_slug": "business_35",
    },
    {
        "category": "人文社科",
        "category_en": "Philosophy & History",
        "books_com_url": "https://www.books.com.tw/web/sys_saletopb/books/04/",
        "toscrape_slug": "philosophy_7",
    },
    {
        "category": "心理勵志",
        "category_en": "Self Help",
        "books_com_url": "https://www.books.com.tw/web/sys_saletopb/books/07/",
        "toscrape_slug": "self-help_41",
    },
    {
        "category": "電腦與科學",
        "category_en": "Science & Computing",
        "books_com_url": "https://www.books.com.tw/web/sys_saletopb/books/19/",
        "toscrape_slug": "science_22",
    },
]

RATING_WORD_MAP = {
    "One": 1,
    "Two": 2,
    "Three": 3,
    "Four": 4,
    "Five": 5,
}


def compute_book_hash(source: str, title: str, url: str) -> str:
    """依據 source|title|url 產生 MD5 唯一書目指紋，供去重與資料庫主鍵使用。"""
    raw_key = f"{source.strip()}|{title.strip()}|{url.strip()}"
    return hashlib.md5(raw_key.encode("utf-8")).hexdigest()


def check_robots_txt(base_url: str, timeout: int = 10) -> Dict[str, Any]:
    """
    擷取目標網站 /robots.txt，統計 Disallow 規則數（呼應爬蟲倫理規範）。
    """
    robots_url = urljoin(base_url, "/robots.txt")
    result = {
        "base_url": base_url,
        "robots_url": robots_url,
        "ok": False,
        "disallow_count": 0,
    }
    try:
        resp = safe_http_get(robots_url, delay=0.5, max_retries=2, timeout=timeout)
        if resp is not None and resp.status_code == 200:
            lines = resp.text.splitlines()
            disallow_rules = [
                line.strip()
                for line in lines
                if line.strip().lower().startswith("disallow:")
            ]
            result["ok"] = True
            result["disallow_count"] = len(disallow_rules)
    except Exception as exc:
        result["error"] = str(exc)
    return result


def safe_http_get(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    delay: float = 2.0,
    max_retries: int = 4,
    timeout: int = 15,
) -> Optional[requests.Response]:
    """
    安全 HTTP GET 函式：
      - 標準瀏覽器 Headers
      - 友善請求延遲（預設 2.0 秒）
      - 遇到 HTTP 403 / 429 自動進行指數退避重試（2.5 × 次數 + 隨機抖動秒數）
      - 優先使用 verify=True，憑證鏈受限時優雅降級為 verify=False 重試
    """
    req_headers = headers or DEFAULT_HEADERS
    verify_ssl = True

    for attempt in range(1, max_retries + 1):
        if delay > 0:
            time.sleep(delay if attempt == 1 else 0)
        try:
            resp = requests.get(
                url,
                headers=req_headers,
                timeout=timeout,
                verify=verify_ssl,
            )
            if resp.status_code in (403, 429):
                wait_sec = 2.5 * attempt + random.uniform(0.5, 1.8)
                print(
                    f"[警告] HTTP {resp.status_code} 限流 ({url})，"
                    f"第 {attempt}/{max_retries} 次退避重試，等待 {wait_sec:.1f} 秒..."
                )
                time.sleep(wait_sec)
                continue
            resp.raise_for_status()
            return resp
        except requests.exceptions.SSLError:
            if verify_ssl:
                print(f"[提示] SSL 憑證驗證失敗，切換相容模式重試：{url}")
                verify_ssl = False
                continue
            break
        except requests.exceptions.RequestException as exc:
            if attempt < max_retries:
                wait_sec = 2.5 * attempt + random.uniform(0.3, 1.2)
                print(
                    f"[警告] 連線異常 ({exc})，"
                    f"第 {attempt}/{max_retries} 次重試，等待 {wait_sec:.1f} 秒..."
                )
                time.sleep(wait_sec)
            else:
                print(f"[錯誤] 超過最大重試次數，放棄請求：{url}")
    return None


class ExchangeRateClient:
    """公開即時匯率 API 客戶端（open.er-api.com，無須金鑰）。"""

    API_URL = "https://open.er-api.com/v6/latest/{base}"

    def fetch_rate(self, base: str = "GBP", target: str = "TWD", fallback: float = 42.9087) -> Dict[str, Any]:
        """取得即時匯率，若離線或失敗則回傳備援匯率。"""
        url = self.API_URL.format(base=base.upper())
        try:
            resp = safe_http_get(url, delay=0.3, max_retries=3, timeout=10)
            if resp is not None:
                data = resp.json()
                rates = data.get("rates", {})
                if target.upper() in rates:
                    rate_val = round(float(rates[target.upper()]), 4)
                    updated_at = data.get("time_last_update_utc", datetime.now(timezone.utc).isoformat())
                    return {
                        "base_currency": base.upper(),
                        "target_currency": target.upper(),
                        "rate": rate_val,
                        "updated_at": updated_at,
                        "source": "open.er-api.com (Live API)",
                    }
        except Exception as exc:
            print(f"[警告] 匯率 API 讀取失敗：{exc}")

        return {
            "base_currency": base.upper(),
            "target_currency": target.upper(),
            "rate": fallback,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "source": "fallback_default",
        }


class BaseCrawler(ABC):
    """抽象爬蟲基底類別（Strategy 設計模式介面）。"""

    def __init__(self, source_name: str, base_url: str, market_name: str):
        self.source_name = source_name
        self.base_url = base_url
        self.market_name = market_name

    def inspect_robots(self) -> Dict[str, Any]:
        """檢查目標網站 robots.txt 規則。"""
        info = check_robots_txt(self.base_url)
        status = "OK" if info["ok"] else "無法取得"
        print(
            f"[robots.txt 檢查] {self.market_name} ({self.base_url}): "
            f"{status} (Disallow 規則數: {info['disallow_count']})"
        )
        return info

    @abstractmethod
    def fetch_books(self, limit_per_category: int = 50, gbp_to_twd: float = 42.9087) -> List[Dict[str, Any]]:
        """由子類別實作書籍資料擷取與解析，回傳標準化字典清單。"""
        raise NotImplementedError


class BooksComCrawler(BaseCrawler):
    """台灣博客來網路書店暢銷榜爬蟲（BeautifulSoup CSS Selector + Regex）。"""

    # lambda 正規化折數（例如「79折」-> 79.0）
    _normalize_discount = staticmethod(
        lambda text: float(m.group(1)) if (m := re.search(r"(\d+(?:\.\d+)?)\s*折", text)) else 100.0
    )

    def __init__(self):
        super().__init__(
            source_name="books.com.tw",
            base_url="https://www.books.com.tw",
            market_name="台灣中文書市",
        )

    def fetch_books(self, limit_per_category: int = 50, gbp_to_twd: float = 42.9087) -> List[Dict[str, Any]]:
        records: List[Dict[str, Any]] = []
        self.inspect_robots()

        for cfg in CATEGORY_CONFIG:
            category = cfg["category"]
            url = cfg["books_com_url"]
            resp = safe_http_get(url, delay=2.0, max_retries=4)
            if resp is None:
                print(f"[跳過] 博客來分類「{category}」無法取得頁面。")
                continue

            resp.encoding = "utf-8"
            soup = BeautifulSoup(resp.text, "html.parser")
            items = soup.select("div.mod_a ul.clearfix li.item")
            if not items:
                items = soup.select("li.item")

            count = 0
            for idx, item in enumerate(items, start=1):
                if count >= limit_per_category:
                    break

                title_tag = item.select_one("div.type02_bd-a h4 a") or item.select_one("h4 a")
                if not title_tag:
                    continue

                title = title_tag.get_text(strip=True)
                book_url = title_tag.get("href", "").split("?")[0]
                if not title:
                    continue

                # 名次擷取
                rank_tag = item.select_one("strong.no") or item.select_one("div.stitle strong")
                rank = int(m.group(1)) if rank_tag and (m := re.search(r"\d+", rank_tag.get_text())) else idx

                # 作者擷取
                author_tag = item.select_one("ul.msg li a")
                author = author_tag.get_text(strip=True) if author_tag else None

                # 優惠價與折數解析
                price_li = item.select_one("li.price_a")
                price_text = price_li.get_text(" ", strip=True) if price_li else ""

                sale_price_match = re.search(r"(\d{2,5})\s*元", price_text)
                sale_price_twd = float(sale_price_match.group(1)) if sale_price_match else None
                discount_rate = self._normalize_discount(price_text)

                # 反推原價
                if sale_price_twd is not None and 0 < discount_rate <= 100:
                    original_price_twd = round(sale_price_twd / (discount_rate / 100.0), 1)
                else:
                    original_price_twd = sale_price_twd

                # 商品編號擷取
                pid_match = re.search(r"/products/([A-Za-z0-9]+)", book_url)
                product_id = pid_match.group(1) if pid_match else ""

                records.append(
                    {
                        "book_hash": compute_book_hash(self.source_name, title, book_url),
                        "source": self.source_name,
                        "market": self.market_name,
                        "category": category,
                        "rank": rank,
                        "product_id": product_id,
                        "title": title,
                        "author": author,
                        "currency": "TWD",
                        "raw_price": sale_price_twd,
                        "original_price_twd": original_price_twd,
                        "sale_price_twd": sale_price_twd,
                        "discount_rate": discount_rate,
                        "rating": None,
                        "stock_status": "In stock",
                        "url": book_url,
                    }
                )
                count += 1

            print(f"[博客來] 分類「{category}」成功解析 {count} 筆")

        print(f"[博客來] 成功解析 {len(CATEGORY_CONFIG)} 大分類共 {len(records)} 筆書籍")
        return records


class BooksToScrapeCrawler(BaseCrawler):
    """國際英文書城爬蟲（lxml XPath + Regex + 自動分頁偵測）。"""

    def __init__(self):
        super().__init__(
            source_name="books.toscrape.com",
            base_url="https://books.toscrape.com",
            market_name="國際英文書市",
        )

    def fetch_books(self, limit_per_category: int = 50, gbp_to_twd: float = 42.9087) -> List[Dict[str, Any]]:
        records: List[Dict[str, Any]] = []

        for cfg in CATEGORY_CONFIG:
            category = cfg["category"]
            slug = cfg["toscrape_slug"]
            page_url = f"{self.base_url}/catalogue/category/books/{slug}/index.html"
            cat_count = 0

            while page_url and cat_count < limit_per_category:
                resp = safe_http_get(page_url, delay=0.5, max_retries=3)
                if resp is None:
                    break

                resp.encoding = "utf-8"
                tree = lxml_html.fromstring(resp.text)
                articles = tree.xpath("//article[@class='product_pod']")

                for art in articles:
                    if cat_count >= limit_per_category:
                        break

                    title_list = art.xpath("./h3/a/@title")
                    href_list = art.xpath("./h3/a/@href")
                    price_list = art.xpath(".//p[@class='price_color']/text()")
                    rating_cls_list = art.xpath("./p[contains(@class,'star-rating')]/@class")
                    stock_list = art.xpath(".//p[contains(@class,'availability')]//text()")

                    if not title_list or not href_list:
                        continue

                    title = title_list[0].strip()
                    book_url = urljoin(page_url, href_list[0].strip())

                    # 英鎊價格 Regex 解析
                    raw_price_text = price_list[0].strip() if price_list else ""
                    price_match = re.search(r"(\d+(?:\.\d+)?)", raw_price_text)
                    gbp_price = float(price_match.group(1)) if price_match else None
                    twd_price = round(gbp_price * gbp_to_twd, 2) if gbp_price is not None else None

                    # 星等解析（1~5）
                    rating = None
                    if rating_cls_list:
                        for word, score in RATING_WORD_MAP.items():
                            if word in rating_cls_list[0]:
                                rating = score
                                break

                    stock_status = " ".join(s.strip() for s in stock_list if s.strip()) or "In stock"

                    cat_count += 1
                    records.append(
                        {
                            "book_hash": compute_book_hash(self.source_name, title, book_url),
                            "source": self.source_name,
                            "market": self.market_name,
                            "category": category,
                            "rank": cat_count,
                            "product_id": "",
                            "title": title,
                            "author": "Unknown (International)",
                            "currency": "GBP",
                            "raw_price": gbp_price,
                            "original_price_twd": twd_price,
                            "sale_price_twd": twd_price,
                            "discount_rate": 100.0,
                            "rating": rating,
                            "stock_status": stock_status,
                            "url": book_url,
                        }
                    )

                # 自動偵測下一頁連結
                next_links = tree.xpath("//li[@class='next']/a/@href")
                if next_links and cat_count < limit_per_category:
                    page_url = urljoin(page_url, next_links[0])
                else:
                    page_url = None

            print(f"[國際書城] 分類「{category}」成功解析 {cat_count} 筆")

        print(f"[國際書城] 以 XPath 成功解析 {len(CATEGORY_CONFIG)} 大分類共 {len(records)} 筆書籍")
        return records


def save_raw_cache(
    books: List[Dict[str, Any]],
    exchange_rate: Dict[str, Any],
    cache_path: str = os.path.join("data", "raw_books_cache.json"),
) -> None:
    """將原始爬取資料與匯率儲存為離線快取 JSON。"""
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    payload = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "exchange_rate": exchange_rate,
        "total_raw_books": len(books),
        "books": books,
    }
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"[快取] 已儲存 {len(books)} 筆原始資料至 {cache_path}")


def load_raw_cache(cache_path: str = os.path.join("data", "raw_books_cache.json")) -> Dict[str, Any]:
    """讀取本地離線快取 JSON。"""
    if not os.path.exists(cache_path):
        raise FileNotFoundError(
            f"找不到離線快取檔：{cache_path}。請先執行 `python main.py --limit 50` 擷取即時資料。"
        )
    with open(cache_path, "r", encoding="utf-8") as f:
        return json.load(f)

# ���ӧ� (C114156213) �T�{ crawler.py ���μҲէ���
