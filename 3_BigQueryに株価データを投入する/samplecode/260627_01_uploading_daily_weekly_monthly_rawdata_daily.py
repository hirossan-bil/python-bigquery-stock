# ================================================
# 260627_01_uploading_daily_weekly_monthly_rawdata_daily.py
#   日足・週足・月足 rawdata の初回取得（backfill）と差分更新（incremental）。
#
#   実行例:
#       python 260627_01_uploading_daily_weekly_monthly_rawdata_daily.py              # incremental
#       python 260627_01_uploading_daily_weekly_monthly_rawdata_daily.py backfill     # 全期間取得
# ================================================
"""rawdata更新スクリプト（日足・週足・月足）。

backfill:
    CSVの全銘柄を8年分yfinanceから取得し、daily/weekly/monthlyテーブルに書き込む。
    dailyはfullgrid（欠損日NULL補完）状態で書き込む。
    テーブルが存在しない場合はDDLを流してから書き込む。

incremental:
    各テーブルの銘柄ごとの最新日から本日までの差分を取得し、MERGEする。
    直近10取引日に更新のない銘柄はdailyから削除する。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

import configurations.config as C
import functions.functions_dailyupdating as FD
import functions.functions_common        as FC


# ================================================
#   backfill
# ================================================
def _build_fullgrid(df: pd.DataFrame) -> pd.DataFrame:
    """yfinanceの日足DataFrameをfullgrid（欠損日NULL補完）状態に整形する。

    Args:
        df: fetch_all_backfill() の出力
            （ticker, trading_date, open, high, low, close, volume, weekly_key,
              monthly_key, market 列）。

    Returns:
        全銘柄×全取引日のグリッド。欠損日のOHLCVはNULL。
    """
    all_dates   = pd.DataFrame({"trading_date": sorted(df["trading_date"].unique())})
    all_tickers = df[["ticker", "market"]].drop_duplicates()

    # 全銘柄×全取引日のグリッド
    all_dates["_key"]   = 1
    all_tickers["_key"] = 1
    grid = all_tickers.merge(all_dates, on="_key").drop(columns="_key")

    # weekly_key / monthly_key をグリッドに付与
    date_col             = pd.to_datetime(grid["trading_date"])
    grid["weekly_key"]   = FD.make_weekly_key(date_col)
    grid["monthly_key"]  = FD.make_monthly_key(date_col)

    # OHLCVをLEFT JOIN（欠損日はNULL）
    df_ohlcv = df[["ticker", "trading_date", "open", "high", "low", "close", "volume"]]
    fullgrid  = grid.merge(df_ohlcv, on=["ticker", "trading_date"], how="left")

    return fullgrid[[
        "ticker", "trading_date",
        "open", "high", "low", "close", "volume",
        "weekly_key", "monthly_key", "market",
    ]]


def run_backfill(client) -> None:
    """初回: 全銘柄8年分を取得してdaily/weekly/monthlyに書き込む。"""
    print("=== backfill 開始 ===")

    # (1) テーブル作成
    FC._ensure_tables(client, C.DDL_DAIRYUPDAING.DDLS())

    # (2) 銘柄マスタ読み込み
    master = FD.load_ticker_master()
    print(f"  対象銘柄数: {len(master):,}")

    # ---(A) 日足 ---
    print("\n--- daily ---")
    print("  yfinanceから取得中...")
    df_daily = FD.fetch_all_backfill(master)
    if df_daily.empty:
        print("  取得データなし。")
    else:
        print(f"  取得行数（OHLCV）: {len(df_daily):,}")
        print("  fullgrid構築・BQ書き込み中...")
        fullgrid = _build_fullgrid(df_daily)
        print(f"  fullgrid行数: {len(fullgrid):,}")
        FD.upsert_to_bq(client, fullgrid)

    # ---(B) 週足 ---
    print("\n--- weekly ---")
    print("  yfinanceから取得中...")
    df_weekly = FD.fetch_weekly_backfill(master)
    if df_weekly.empty:
        print("  取得データなし。")
    else:
        print(f"  取得行数: {len(df_weekly):,}")
        FD.upsert_weekly_to_bq(client, df_weekly)

    # ---(C) 月足 ---
    print("\n--- monthly ---")
    print("  yfinanceから取得中...")
    df_monthly = FD.fetch_monthly_backfill(master)
    if df_monthly.empty:
        print("  取得データなし。")
    else:
        print(f"  取得行数: {len(df_monthly):,}")
        FD.upsert_monthly_to_bq(client, df_monthly)

    print("\n=== backfill 完了 ===")


# ================================================
#   incremental
# ================================================
def run_incremental(client) -> None:
    """差分更新: 各テーブルの最新日から本日までを取得してMERGEする。"""
    print("=== incremental 開始 ===")

    # (1) テーブル確認
    FC._ensure_tables(client, C.DDL_DAIRYUPDAING.DDLS())

    # (2) 銘柄マスタ読み込み
    master = FD.load_ticker_master()

    # ---(A) 日足 ---
    print("\n--- daily ---")
    df_daily = FD.fetch_incremental(client, master)
    if df_daily.empty:
        print("  新着データなし。")
    else:
        print(f"  差分行数: {len(df_daily):,}")
        FD.upsert_to_bq(client, df_daily)
        FD.delete_stale_tickers(client)

    # ---(B) 週足 ---
    print("\n--- weekly ---")
    df_weekly = FD.fetch_weekly_incremental(client, master)
    if df_weekly.empty:
        print("  新着データなし。")
    else:
        print(f"  差分行数: {len(df_weekly):,}")
        FD.upsert_weekly_to_bq(client, df_weekly)

    # ---(C) 月足 ---
    print("\n--- monthly ---")
    df_monthly = FD.fetch_monthly_incremental(client, master)
    if df_monthly.empty:
        print("  新着データなし。")
    else:
        print(f"  差分行数: {len(df_monthly):,}")
        FD.upsert_monthly_to_bq(client, df_monthly)

    print("\n=== incremental 完了 ===")


# ================================================
#   エントリ
# ================================================
def main() -> int:
    mode = sys.argv[1].strip().lower() if len(sys.argv) > 1 else C.MODE.INCREMENTAL

    if mode not in (C.MODE.BACKFILL, C.MODE.INCREMENTAL):
        print(f"不正なモード: {mode!r}  (backfill / incremental)", file=sys.stderr)
        return 2

    client = FC._get_client()

    if mode == C.MODE.BACKFILL:
        run_backfill(client)
    else:
        run_incremental(client)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
