# -*- coding: utf-8 -*-
"""
visualizer.py - 多維度靜態與互動視覺化模組 (副程式 3)
==============================================================================
負責人員：智慧商務系 曾仕杰 (C114156230)
開發分支：docs/visualizer-notes
類別封裝：BookVisualizer

【模組核心職責】
本模組負責接收 warehouse.py 清洗與聚合後的跨市場書籍資料，透過 Matplotlib /
Seaborn 與 Plotly 產出 5 張高解析度靜態分析圖表及 1 份互動式儀表板。

【輸出成果 (統一存放於 output/ 目錄)】
1. 01_avg_price_comparison.png     - 各分類平均售價跨市場長條圖 (台灣 vs 國際)
2. 02_price_distribution_boxplot.png - 跨市場各分類定價分佈與離群值箱型圖
3. 03_discount_and_rank_analysis.png - 博客來折扣直方圖 + 暢銷名次對售價迴歸趨勢圖
4. 04_rating_and_price_heatmap.png   - 國際書城星等箱型圖 + 分類 x 星等熱力圖
5. 05_price_tier_and_top_authors.png - 台灣價格帶占比圓餅圖 + Top 10 暢銷作者排行圖
6. 06_interactive_dashboard.html     - Plotly 2x2 互動式整合儀表板

【備註】
- 確認相關圖表與 HTML 儀表板檔案已完整產出於 output/ 目錄下。
==============================================================================
"""

import os
from typing import Dict

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import seaborn as sns


class BookVisualizer:
    """跨市場書籍大數據視覺化管線類別。"""

    PALETTE = {
        "tw": "#2E86AB",
        "intl": "#E07A5F",
        "navy": "#1B365D",
        "teal": "#2A9D8F",
        "gold": "#F4A261",
    }

    def __init__(self, output_dir: str = "output"):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        self._configure_chinese_font()

    def _configure_chinese_font(self) -> None:
        """自動偵測並設定系統繁體中文字型，避免圖表文字變方框。"""
        candidates = [
            "Microsoft JhengHei",
            "Microsoft YaHei",
            "Noto Sans CJK TC",
            "Noto Sans TC",
            "PingFang TC",
            "Heiti TC",
            "PMingLiU",
        ]
        available_fonts = {f.name for f in fm.fontManager.ttflist}
        chosen = None
        for name in candidates:
            if name in available_fonts:
                chosen = name
                break

        if chosen:
            plt.rcParams["font.sans-serif"] = [chosen, "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False
        sns.set_theme(style="whitegrid", font=chosen or "DejaVu Sans")
        plt.rcParams["axes.unicode_minus"] = False

    def generate_all(self, df: pd.DataFrame, exchange_rate: Dict) -> None:
        """一次產生 5 張 300 DPI PNG 靜態圖表與 1 份 Plotly 互動式 HTML 儀表板。"""
        rate_val = float(exchange_rate.get("rate", 42.9087))
        self.plot_01_avg_price_comparison(df, rate_val)
        self.plot_02_price_distribution_boxplot(df)
        self.plot_03_discount_and_rank_analysis(df)
        self.plot_04_rating_and_price_heatmap(df)
        self.plot_05_price_tier_and_top_authors(df)
        self.plot_06_interactive_dashboard(df, rate_val)
        print(f"[視覺化] 已產生 5 張 300 DPI PNG 靜態圖表 + 1 份 Plotly HTML 互動儀表板（{self.output_dir}/）")

    def plot_01_avg_price_comparison(self, df: pd.DataFrame, rate_val: float) -> str:
        """圖 1：跨市場各分類平均售價長條圖。"""
        grouped = df.groupby(["category", "market"], as_index=False)["sale_price_twd"].mean()
        fig, ax = plt.subplots(figsize=(10, 6))
        sns.barplot(
            data=grouped,
            x="category",
            y="sale_price_twd",
            hue="market",
            palette={"台灣中文書市": self.PALETTE["tw"], "國際英文書市": self.PALETTE["intl"]},
            ax=ax,
        )
        for container in ax.containers:
            ax.bar_label(container, fmt="NT$ %.0f", padding=3, fontsize=9)

        ax.set_title(f"跨市場書籍分類平均售價比較（台灣博客來 vs 國際英文書城，匯率 GBP/TWD = {rate_val:.2f}）", fontsize=13, pad=12)
        ax.set_xlabel("書籍分類")
        ax.set_ylabel("平均售價（新台幣 TWD）")
        ax.legend(title="書市來源")
        fig.tight_layout()
        out_path = os.path.join(self.output_dir, "01_avg_price_comparison.png")
        fig.savefig(out_path, dpi=300)
        plt.close(fig)
        return out_path

    def plot_02_price_distribution_boxplot(self, df: pd.DataFrame) -> str:
        """圖 2：跨市場各分類定價分佈與離群值對比箱型圖。"""
        tw_df = df[df["market"] == "台灣中文書市"]
        intl_df = df[df["market"] == "國際英文書市"]

        fig, axes = plt.subplots(1, 2, figsize=(13, 6))
        sns.boxplot(data=tw_df, x="category", y="sale_price_twd", palette="Blues", ax=axes[0])
        axes[0].set_title("台灣博客來暢銷書各分類售價分佈")
        axes[0].set_xlabel("書籍分類")
        axes[0].set_ylabel("優惠價（TWD）")
        axes[0].tick_params(axis="x", rotation=15)

        sns.boxplot(data=intl_df, x="category", y="sale_price_twd", palette="Oranges", ax=axes[1])
        axes[1].set_title("國際英文書城各分類售價分佈（換算 TWD）")
        axes[1].set_xlabel("書籍分類")
        axes[1].set_ylabel("定價換算（TWD）")
        axes[1].tick_params(axis="x", rotation=15)

        fig.suptitle("跨市場各分類書籍定價分佈與離群值對比分析", fontsize=14, y=1.01)
        fig.tight_layout()
        out_path = os.path.join(self.output_dir, "02_price_distribution_boxplot.png")
        fig.savefig(out_path, dpi=300, bbox_inches="tight")
        plt.close(fig)
        return out_path

    def plot_03_discount_and_rank_analysis(self, df: pd.DataFrame) -> str:
        """圖 3：博客來折扣分佈直方圖 + 暢銷名次對售價迴歸趨勢圖。"""
        tw_df = df[df["market"] == "台灣中文書市"].copy()
        fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))

        if not tw_df.empty:
            avg_disc = tw_df["discount_pct"].mean()
            sns.histplot(tw_df["discount_pct"], bins=15, kde=True, color=self.PALETTE["tw"], ax=axes[0])
            axes[0].axvline(avg_disc, color="red", linestyle="--", linewidth=1.8, label=f"平均折數：{avg_disc:.1f} 折")
            axes[0].set_title("台灣博客來暢銷書折扣分佈直方圖")
            axes[0].set_xlabel("折扣百分比（%，數值越低代表折扣越深）")
            axes[0].set_ylabel("書籍數量（本）")
            axes[0].legend()

            sns.scatterplot(data=tw_df, x="rank", y="sale_price_twd", hue="category", alpha=0.8, ax=axes[1])
            sns.regplot(
                data=tw_df, x="rank", y="sale_price_twd",
                scatter=False, color="#333333", line_kws={"linestyle": "--", "linewidth": 1.5}, ax=axes[1],
            )
            axes[1].set_title("暢銷榜名次與書籍售價關聯趨勢圖")
            axes[1].set_xlabel("分類暢銷榜名次（1 = 最暢銷）")
            axes[1].set_ylabel("優惠價（TWD）")
            axes[1].legend(title="分類", fontsize=8)

        fig.tight_layout()
        out_path = os.path.join(self.output_dir, "03_discount_and_rank_analysis.png")
        fig.savefig(out_path, dpi=300)
        plt.close(fig)
        return out_path

    def plot_04_rating_and_price_heatmap(self, df: pd.DataFrame) -> str:
        """圖 4：國際英文書城星等評分箱型圖 + 分類 × 星等數量熱力圖。"""
        intl_df = df[(df["market"] == "國際英文書市") & (df["has_rating"] == 1)].copy()
        fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))

        if not intl_df.empty:
            intl_df["rating_int"] = intl_df["rating"].astype(int)
            sns.boxplot(data=intl_df, x="rating_int", y="sale_price_twd", palette="YlOrBr", ax=axes[0])
            axes[0].set_title("國際英文書城：星等評分與書籍定價分佈")
            axes[0].set_xlabel("星等評分（1 ~ 5 顆星）")
            axes[0].set_ylabel("書籍定價（換算 TWD）")

            pivot = pd.crosstab(intl_df["category"], intl_df["rating_int"])
            pivot = pivot.reindex(columns=[1, 2, 3, 4, 5], fill_value=0)
            sns.heatmap(pivot, annot=True, fmt="d", cmap="YlGnBu", ax=axes[1])
            axes[1].set_title("國際英文書城：各分類與星等評分分佈熱力圖")
            axes[1].set_xlabel("星等評分（顆星）")
            axes[1].set_ylabel("書籍分類")

        fig.tight_layout()
        out_path = os.path.join(self.output_dir, "04_rating_and_price_heatmap.png")
        fig.savefig(out_path, dpi=300)
        plt.close(fig)
        return out_path

    def plot_05_price_tier_and_top_authors(self, df: pd.DataFrame) -> str:
        """圖 5：台灣價格帶占比圓餅圖 + Top 10 暢銷作者排行橫向長條圖。"""
        tw_df = df[df["market"] == "台灣中文書市"].copy()
        fig, axes = plt.subplots(1, 2, figsize=(13, 5.8))

        if not tw_df.empty:
            tier_counts = tw_df["price_tier"].value_counts()
            total = tier_counts.sum()
            labels = [f"{tier}: {cnt} 本 ({cnt/total*100:.1f}%)" for tier, cnt in tier_counts.items()]
            colors = ["#38BDF8", "#3B82F6", "#4338CA", "#DB2777"][: len(tier_counts)]
            wedges, _, _ = axes[0].pie(
                tier_counts.values,
                colors=colors,
                autopct=lambda pct: f"{pct:.1f}%" if pct >= 5 else "",
                startangle=140,
                wedgeprops={"edgecolor": "white", "linewidth": 1.2},
            )
            axes[0].legend(wedges, labels, title="價格帶分佈", loc="lower center", bbox_to_anchor=(0.5, -0.22), ncol=2, fontsize=8)
            axes[0].set_title("台灣博客來暢銷書價格帶占比（圓餅圖）")

            author_counts = (
                tw_df[tw_df["author"] != "未知作者"]["author"]
                .value_counts()
                .head(10)
                .sort_values(ascending=True)
            )
            bars = axes[1].barh(author_counts.index, author_counts.values, color=self.PALETTE["teal"])
            axes[1].bar_label(bars, padding=3, fontsize=9)
            axes[1].set_title("台灣博客來暢銷榜上榜次數最多作者 Top 10")
            axes[1].set_xlabel("上榜書籍本數")
            axes[1].set_ylabel("作者姓名")

        fig.tight_layout()
        out_path = os.path.join(self.output_dir, "05_price_tier_and_top_authors.png")
        fig.savefig(out_path, dpi=300, bbox_inches="tight")
        plt.close(fig)
        return out_path

    def plot_06_interactive_dashboard(self, df: pd.DataFrame, rate_val: float) -> str:
        """圖 6（加分項目）：Plotly 2×2 互動式整合儀表板 HTML。"""
        tw_df = df[df["market"] == "台灣中文書市"].copy()
        intl_df = df[df["market"] == "國際英文書市"].copy()

        fig = make_subplots(
            rows=2,
            cols=2,
            subplot_titles=(
                "跨市場各分類平均售價（TWD）",
                "台灣博客來：名次 vs 優惠價分佈",
                "台灣博客來價格帶占比",
                "國際英文書城：星等 vs 定價（TWD）",
            ),
            specs=[[{"type": "bar"}, {"type": "scatter"}], [{"type": "pie"}, {"type": "box"}]],
        )

        # (1,1) 平均售價長條圖
        avg_df = df.groupby(["category", "market"], as_index=False)["sale_price_twd"].mean()
        for market, color in [("台灣中文書市", self.PALETTE["tw"]), ("國際英文書市", self.PALETTE["intl"])]:
            sub = avg_df[avg_df["market"] == market]
            fig.add_trace(
                go.Bar(x=sub["category"], y=sub["sale_price_twd"], name=market, marker_color=color),
                row=1, col=1,
            )

        # (1,2) 台灣名次 vs 價格散佈圖（使用 lambda 建構 Hover 文字）
        if not tw_df.empty:
            hover_tw = tw_df.apply(
                lambda r: f"《{r['title']}》<br>作者：{r['author']}<br>優惠價：NT$ {r['sale_price_twd']:.0f}（{r['discount_pct']:.0f} 折）",
                axis=1,
            )
            fig.add_trace(
                go.Scatter(
                    x=tw_df["rank"],
                    y=tw_df["sale_price_twd"],
                    mode="markers",
                    name="博客來書目",
                    text=hover_tw,
                    hoverinfo="text",
                    marker=dict(color=self.PALETTE["tw"], size=7, opacity=0.75),
                ),
                row=1, col=2,
            )

            # (2,1) 台灣價格帶圓餅圖
            tier_counts = tw_df["price_tier"].value_counts()
            fig.add_trace(
                go.Pie(labels=tier_counts.index, values=tier_counts.values, name="價格帶"),
                row=2, col=1,
            )

        # (2,2) 國際星等 vs 價格箱型圖
        intl_rated = intl_df[intl_df["has_rating"] == 1]
        if not intl_rated.empty:
            fig.add_trace(
                go.Box(
                    x=intl_rated["rating"].astype(int).astype(str) + " ★",
                    y=intl_rated["sale_price_twd"],
                    name="國際星等定價",
                    marker_color=self.PALETTE["intl"],
                    text=intl_rated["title"],
                ),
                row=2, col=2,
            )

        fig.update_layout(
            title=f"跨市場書籍電商大數據分析互動式儀表板（匯率 GBP/TWD = {rate_val:.4f}）",
            height=820,
            barmode="group",
            template="plotly_white",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )

        out_path = os.path.join(self.output_dir, "06_interactive_dashboard.html")
        fig.write_html(out_path, include_plotlyjs="cdn")
        return out_path
