# ================================================
# functions_dailyupdating.py
#   rawdata（日足・週足・月足）更新パイプラインのヘルパー群
#
#   対応スクリプト: main/260627_01_uploading_daily_weekly_monthly_rawdata_daily.py
#
#   ※ 元ファイルには特徴量計算（SMA/EMA/MACD大循環）用の関数も
#      同居していましたが、別記事（特徴量計算編）のスコープのため
#      本リポジトリでは rawdata更新に関わる関数のみ抜粋しています。
# ================================================
from __future__ import annotations

import datetime as dt
import time

import pandas as pd
import yfinance as yf
from google.cloud import bigquery
from google.cloud.bigquery.table import RowIterator

from configurations import config as C


# ================================================
#   BigQuery クライアント
# ================================================
def get_client() -> bigquery.Client:
    """ロケーション固定の BigQuery クライアントを返す。"""
    return bigquery.Client(project=C.BQ.PROJECT, location=C.BQ.LOCATION)


def run_sql(client: bigquery.Client, sql: str) -> RowIterator:
    """SQL を同期実行して結果イテレータを返す。"""
    return client.query(sql).result()


# ================================================
#   銘柄マスタ
# ================================================
def load_ticker_master() -> pd.DataFrame:
    """CSVから銘柄マスタを読み込む。

    Returns:
        ticker（コード+"T"なし）, market 列を持つ DataFrame。
    """
    df = pd.read_csv(C.TICKER_CSV, usecols=["コード", "市場"], dtype=str)
    df = df.rename(columns={"コード": "ticker", "市場": "market"})
    df["ticker"] = df["ticker"].str.strip()
    df["market"] = df["market"].str.strip()
    return df.reset_index(drop=True)


# ================================================
#   キー生成
# ================================================
def make_weekly_key(date: pd.Series) -> pd.Series:
    """weekly_key を生成する。

    「その日が属する週の前週」を一意に識別する整数キー。
    前週月曜日の yyyymmdd を整数にしたもの。

    例: 2025-06-27（金）が属する週 = 2025-06-23週
        前週 = 2025-06-16週
        weekly_key = 20250616
    """
    # isocalendar で週初月曜日を計算
    monday_of_week = date - pd.to_timedelta(date.dt.dayofweek, unit="D")
    prev_monday    = monday_of_week - pd.Timedelta(weeks=1)
    return prev_monday.dt.strftime("%Y%m%d").astype(int)


def make_monthly_key(date: pd.Series) -> pd.Series:
    """monthly_key を生成する。

    「その日が属する月の前月」を一意に識別する整数キー。
    前月の yyyymm00 を整数にしたもの（例: 2025年6月 → 202505）。
    """
    year  = date.dt.year
    month = date.dt.month
    prev_month = month - 1
    prev_year  = year.where(prev_month > 0, year - 1)
    prev_month = prev_month.where(prev_month > 0, 12)
    return (prev_year * 100 + prev_month).astype(int)


# ================================================
#   yfinance 取得（日足）
# ================================================
def _fetch_batch(
    tickers: list[str],
    start: str | None = None,
    period: str | None = None,
) -> pd.DataFrame:
    """yfinance で1バッチ分取得して整形する。

    Args:
        tickers: コード一覧（".T" サフィックスなし）。
        start:   取得開始日（incremental 用、ISO形式）。
        period:  取得期間（backfill 用、"8y" など）。

    Returns:
        ticker, trading_date, open, high, low, close, volume 列の DataFrame。
    """
    yf_tickers = [t + C.YF.SUFFIX for t in tickers]

    if period:
        raw = yf.download(
            yf_tickers,
            period=period,
            interval=C.YF.INTERVAL_DAILY,
            auto_adjust=True,
            group_by="ticker",
            progress=False,
        )
    else:
        raw = yf.download(
            yf_tickers,
            start=start,
            interval=C.YF.INTERVAL_DAILY,
            auto_adjust=True,
            group_by="ticker",
            progress=False,
        )

    if raw.empty:
        return pd.DataFrame()

    # マルチインデックスを解除して縦持ちに変換
    records = []
    for ticker_yf in yf_tickers:
        ticker = ticker_yf.replace(C.YF.SUFFIX, "")
        try:
            if len(yf_tickers) == 1:
                df_t = raw.copy()
            else:
                df_t = raw[ticker_yf].copy()
        except KeyError:
            continue

        df_t = df_t.dropna(subset=["Close"])
        if df_t.empty:
            continue

        df_t = df_t.reset_index()
        df_t["ticker"] = ticker
        df_t = df_t.rename(columns={
            "Date":   "trading_date",
            "Open":   "open",
            "High":   "high",
            "Low":    "low",
            "Close":  "close",
            "Volume": "volume",
        })

        # 負の値をNULLに変換（yfinanceのデータ異常対策）
        for col in ["open", "high", "low", "close"]:
            df_t[col] = df_t[col].where(df_t[col] > 0, other=None)
        df_t["volume"] = df_t["volume"].where(df_t["volume"] >= 0, other=None)

        df_t["trading_date"] = pd.to_datetime(df_t["trading_date"]).dt.date
        records.append(df_t[["ticker", "trading_date", "open", "high", "low", "close", "volume"]])

    if not records:
        return pd.DataFrame()

    return pd.concat(records, ignore_index=True)


def fetch_all_backfill(tickers_master: pd.DataFrame) -> pd.DataFrame:
    """全銘柄を8年分バッチ取得する（初回用）。

    Args:
        tickers_master: load_ticker_master() の出力。

    Returns:
        OHLCV + ticker + weekly_key + monthly_key + market を持つ DataFrame。
    """
    tickers = tickers_master["ticker"].tolist()
    all_parts: list[pd.DataFrame] = []

    for i in range(0, len(tickers), C.YF.BATCH_SIZE):
        batch = tickers[i: i + C.YF.BATCH_SIZE]
        df_batch = _fetch_batch(batch, period=C.YF.PERIOD_BACKFILL)
        if not df_batch.empty:
            all_parts.append(df_batch)
        print(f"  backfill batch {i // C.YF.BATCH_SIZE + 1} / {-(-len(tickers) // C.YF.BATCH_SIZE)} done")
        time.sleep(0.5)    # API負荷軽減

    if not all_parts:
        return pd.DataFrame()

    df = pd.concat(all_parts, ignore_index=True)
    return _attach_keys_and_market(df, tickers_master)


def fetch_incremental(
    client: bigquery.Client,
    tickers_master: pd.DataFrame,
) -> pd.DataFrame:
    """テーブル内の最新日から本日までの差分を取得する（差分更新用）。

    Args:
        client:         BigQuery クライアント。
        tickers_master: load_ticker_master() の出力。

    Returns:
        差分分の OHLCV + ticker + weekly_key + monthly_key + market DataFrame。
        新着なければ空 DataFrame。
    """
    # |(1) テーブル内の銘柄と最新日を取得
    sql = f"""
    SELECT ticker, MAX(trading_date) AS last_date
    FROM `{C.BQ.TBL_DAILY}`
    GROUP BY ticker
    """
    try:
        last_dates = {
            row["ticker"]: row["last_date"]
            for row in run_sql(client, sql)
        }
    except Exception:
        last_dates = {}

    if not last_dates:
        print("テーブルが空です。backfill を実行してください。")
        return pd.DataFrame()

    # |(2) テーブル内の銘柄のみ対象（マスタと突合）
    target_tickers = [
        t for t in tickers_master["ticker"].tolist()
        if t in last_dates
    ]

    # |(3) 最古の last_date の翌日を start にして一括取得
    #      （銘柄ごとに start が違うと API コールが増えるため、
    #        最古の翌日から取得して後でフィルタする）
    oldest_last = min(last_dates.values())
    start_date  = (
        dt.date.fromisoformat(str(oldest_last)) + dt.timedelta(days=1)
    ).isoformat()

    today = dt.date.today().isoformat()
    if start_date > today:
        print("新着データなし。")
        return pd.DataFrame()

    print(f"  差分取得: {start_date} ～ {today}")

    all_parts: list[pd.DataFrame] = []
    for i in range(0, len(target_tickers), C.YF.BATCH_SIZE):
        batch = target_tickers[i: i + C.YF.BATCH_SIZE]
        df_batch = _fetch_batch(batch, start=start_date)
        if not df_batch.empty:
            all_parts.append(df_batch)
        time.sleep(0.5)

    if not all_parts:
        return pd.DataFrame()

    df = pd.concat(all_parts, ignore_index=True)

    # |(4) 銘柄ごとに last_date より後の行だけ残す
    df["trading_date"] = pd.to_datetime(df["trading_date"]).dt.date
    df = df[
        df.apply(
            lambda r: r["trading_date"] > dt.date.fromisoformat(
                str(last_dates.get(r["ticker"], dt.date.min))
            ),
            axis=1,
        )
    ]

    if df.empty:
        return pd.DataFrame()

    return _attach_keys_and_market(df, tickers_master)


def _attach_keys_and_market(
    df: pd.DataFrame,
    tickers_master: pd.DataFrame,
) -> pd.DataFrame:
    """weekly_key / monthly_key / market を付与する。"""
    df = df.copy()
    date_col = pd.to_datetime(df["trading_date"])
    df["weekly_key"]  = make_weekly_key(date_col)
    df["monthly_key"] = make_monthly_key(date_col)
    df = df.merge(tickers_master[["ticker", "market"]], on="ticker", how="left")
    return df


# ================================================
#   BigQuery 書き込み（日足）
# ================================================
def upsert_to_bq(client: bigquery.Client, df: pd.DataFrame) -> None:
    """DataFrame を daily テーブルに UPSERT（MERGE）する。

    staging テーブルを経由して (ticker, trading_date) キーで MERGE。
    """
    if df.empty:
        return

    staging = f"{C.BQ.TBL_DAILY}__staging"

    # |(1) スキーマ取得・DATE型変換
    dest_schema = client.get_table(C.BQ.TBL_DAILY).schema
    load_schema = [f for f in dest_schema if f.name in df.columns]
    for f in load_schema:
        if f.field_type == "DATE":
            df[f.name] = pd.to_datetime(df[f.name]).dt.date

    # |(2) staging にロード
    job_cfg = bigquery.LoadJobConfig(
        write_disposition="WRITE_TRUNCATE",
        schema=load_schema,
    )
    client.load_table_from_dataframe(df, staging, job_config=job_cfg).result()

    # |(3) MERGE
    key_cols    = ("ticker", "trading_date")
    all_cols    = list(df.columns)
    update_cols = [c for c in all_cols if c not in key_cols]
    on_clause   = " AND ".join(f"T.{k}=S.{k}" for k in key_cols)
    set_clause  = ", ".join(f"{c}=S.{c}" for c in update_cols)
    ins_cols    = ", ".join(all_cols)
    ins_vals    = ", ".join(f"S.{c}" for c in all_cols)

    merge_sql = f"""
    MERGE `{C.BQ.TBL_DAILY}` AS T
    USING `{staging}` AS S
    ON {on_clause}
    WHEN MATCHED     THEN UPDATE SET {set_clause}
    WHEN NOT MATCHED THEN INSERT ({ins_cols}) VALUES ({ins_vals})
    """
    run_sql(client, merge_sql)

    # |(4) staging 削除
    client.delete_table(staging, not_found_ok=True)
    print(f"  MERGE完了: {len(df):,} 行")


# ================================================
#   週足・月足の取得・書き込み
# ================================================

def _fetch_batch_wm(
    tickers: list[str],
    interval: str,
    start: str | None = None,
    period: str | None = None,
) -> pd.DataFrame:
    """yfinanceで週足・月足を1バッチ分取得して整形する。

    Args:
        tickers:  コード一覧（".T"サフィックスなし）。
        interval: "1wk" or "1mo"。
        start:    取得開始日（incremental用、ISO形式）。
        period:   取得期間（backfill用、"8y"など）。

    Returns:
        ticker, date_col（週月の開始日）, open, high, low, close, volume 列の DataFrame。
    """
    yf_tickers = [t + C.YF.SUFFIX for t in tickers]

    if period:
        raw = yf.download(
            yf_tickers,
            period=period,
            interval=interval,
            auto_adjust=True,
            group_by="ticker",
            progress=False,
        )
    else:
        raw = yf.download(
            yf_tickers,
            start=start,
            interval=interval,
            auto_adjust=True,
            group_by="ticker",
            progress=False,
        )

    if raw.empty:
        return pd.DataFrame()

    records = []
    for ticker_yf in yf_tickers:
        ticker = ticker_yf.replace(C.YF.SUFFIX, "")
        try:
            df_t = raw.copy() if len(yf_tickers) == 1 else raw[ticker_yf].copy()
        except KeyError:
            continue

        df_t = df_t.dropna(subset=["Close"])
        if df_t.empty:
            continue

        df_t = df_t.reset_index()
        df_t["ticker"] = ticker
        df_t = df_t.rename(columns={
            "Date":   "date_col",
            "Open":   "open",
            "High":   "high",
            "Low":    "low",
            "Close":  "close",
            "Volume": "volume",
        })

        # 負の値をNULLに変換（yfinanceのデータ異常対策）
        for col in ["open", "high", "low", "close"]:
            df_t[col] = df_t[col].where(df_t[col] > 0, other=None)
        df_t["volume"] = df_t["volume"].where(df_t["volume"] >= 0, other=None)

        df_t["date_col"] = pd.to_datetime(df_t["date_col"]).dt.date
        records.append(df_t[["ticker", "date_col", "open", "high", "low", "close", "volume"]])

    if not records:
        return pd.DataFrame()

    return pd.concat(records, ignore_index=True)


def fetch_weekly_backfill(tickers_master: pd.DataFrame) -> pd.DataFrame:
    """全銘柄の週足を8年分取得し、weekly_keyを付与して返す（初回用）。

    Returns:
        ticker, weekly_key, open, high, low, close, volume, market を持つ DataFrame。
    """
    tickers = tickers_master["ticker"].tolist()
    all_parts: list[pd.DataFrame] = []

    for i in range(0, len(tickers), C.YF.BATCH_SIZE):
        batch    = tickers[i: i + C.YF.BATCH_SIZE]
        df_batch = _fetch_batch_wm(batch, C.YF.INTERVAL_WEEKLY, period=C.YF.PERIOD_BACKFILL)
        if not df_batch.empty:
            all_parts.append(df_batch)
        print(f"  weekly backfill batch {i // C.YF.BATCH_SIZE + 1} / {-(-len(tickers) // C.YF.BATCH_SIZE)} done")
        time.sleep(0.5)

    if not all_parts:
        return pd.DataFrame()

    df = pd.concat(all_parts, ignore_index=True)
    return _attach_weekly_key_and_market(df, tickers_master)


def fetch_monthly_backfill(tickers_master: pd.DataFrame) -> pd.DataFrame:
    """全銘柄の月足を8年分取得し、monthly_keyを付与して返す（初回用）。

    Returns:
        ticker, monthly_key, open, high, low, close, volume, market を持つ DataFrame。
    """
    tickers = tickers_master["ticker"].tolist()
    all_parts: list[pd.DataFrame] = []

    for i in range(0, len(tickers), C.YF.BATCH_SIZE):
        batch    = tickers[i: i + C.YF.BATCH_SIZE]
        df_batch = _fetch_batch_wm(batch, C.YF.INTERVAL_MONTHLY, period=C.YF.PERIOD_BACKFILL)
        if not df_batch.empty:
            all_parts.append(df_batch)
        print(f"  monthly backfill batch {i // C.YF.BATCH_SIZE + 1} / {-(-len(tickers) // C.YF.BATCH_SIZE)} done")
        time.sleep(0.5)

    if not all_parts:
        return pd.DataFrame()

    df = pd.concat(all_parts, ignore_index=True)
    return _attach_monthly_key_and_market(df, tickers_master)


def fetch_weekly_incremental(
    client: bigquery.Client,
    tickers_master: pd.DataFrame,
) -> pd.DataFrame:
    """weeklyテーブルの最新weekly_keyから差分を取得する（差分更新用）。"""
    sql = f"""
    SELECT ticker, MAX(weekly_key) AS last_key
    FROM `{C.BQ.TBL_WEEKLY}`
    GROUP BY ticker
    """
    try:
        last_keys = {row["ticker"]: row["last_key"] for row in run_sql(client, sql)}
    except Exception:
        last_keys = {}

    if not last_keys:
        print("weeklyテーブルが空です。backfillを実行してください。")
        return pd.DataFrame()

    target_tickers = [t for t in tickers_master["ticker"].tolist() if t in last_keys]

    # 最古のweekly_key（yyyymmdd整数）を日付に変換してstart_dateにする
    oldest_key  = min(last_keys.values())
    oldest_date = dt.date(oldest_key // 10000, (oldest_key % 10000) // 100, oldest_key % 100)
    start_date  = (oldest_date + dt.timedelta(weeks=1)).isoformat()

    today = dt.date.today().isoformat()
    if start_date > today:
        print("weekly新着データなし。")
        return pd.DataFrame()

    print(f"  weekly差分取得: {start_date} ～ {today}")

    all_parts: list[pd.DataFrame] = []
    for i in range(0, len(target_tickers), C.YF.BATCH_SIZE):
        batch    = target_tickers[i: i + C.YF.BATCH_SIZE]
        df_batch = _fetch_batch_wm(batch, C.YF.INTERVAL_WEEKLY, start=start_date)
        if not df_batch.empty:
            all_parts.append(df_batch)
        time.sleep(0.5)

    if not all_parts:
        return pd.DataFrame()

    df = pd.concat(all_parts, ignore_index=True)

    # 銘柄ごとに last_key より後の行だけ残す
    df = _attach_weekly_key_and_market(df, tickers_master)
    df = df[
        df.apply(lambda r: r["weekly_key"] > last_keys.get(r["ticker"], 0), axis=1)
    ]
    return df


def fetch_monthly_incremental(
    client: bigquery.Client,
    tickers_master: pd.DataFrame,
) -> pd.DataFrame:
    """monthlyテーブルの最新monthly_keyから差分を取得する（差分更新用）。"""
    sql = f"""
    SELECT ticker, MAX(monthly_key) AS last_key
    FROM `{C.BQ.TBL_MONTHLY}`
    GROUP BY ticker
    """
    try:
        last_keys = {row["ticker"]: row["last_key"] for row in run_sql(client, sql)}
    except Exception:
        last_keys = {}

    if not last_keys:
        print("monthlyテーブルが空です。backfillを実行してください。")
        return pd.DataFrame()

    target_tickers = [t for t in tickers_master["ticker"].tolist() if t in last_keys]

    # 最古のmonthly_key（yyyymm整数）を日付に変換してstart_dateにする
    oldest_key  = min(last_keys.values())
    oldest_year = oldest_key // 100
    oldest_mon  = oldest_key % 100
    # 翌月の1日をstart_dateに
    if oldest_mon == 12:
        start_date = dt.date(oldest_year + 1, 1, 1).isoformat()
    else:
        start_date = dt.date(oldest_year, oldest_mon + 1, 1).isoformat()

    today = dt.date.today().isoformat()
    if start_date > today:
        print("monthly新着データなし。")
        return pd.DataFrame()

    print(f"  monthly差分取得: {start_date} ～ {today}")

    all_parts: list[pd.DataFrame] = []
    for i in range(0, len(target_tickers), C.YF.BATCH_SIZE):
        batch    = target_tickers[i: i + C.YF.BATCH_SIZE]
        df_batch = _fetch_batch_wm(batch, C.YF.INTERVAL_MONTHLY, start=start_date)
        if not df_batch.empty:
            all_parts.append(df_batch)
        time.sleep(0.5)

    if not all_parts:
        return pd.DataFrame()

    df = pd.concat(all_parts, ignore_index=True)

    # 銘柄ごとに last_key より後の行だけ残す
    df = _attach_monthly_key_and_market(df, tickers_master)
    df = df[
        df.apply(lambda r: r["monthly_key"] > last_keys.get(r["ticker"], 0), axis=1)
    ]
    return df


def _attach_weekly_key_and_market(
    df: pd.DataFrame,
    tickers_master: pd.DataFrame,
) -> pd.DataFrame:
    """weekly_key（その週の月曜日のyyyymmdd整数）とmarketを付与する。"""
    df = df.copy()
    date_col = pd.to_datetime(df["date_col"])
    # yfinanceの週足のDateは週の月曜日なのでそのままyyyymmdd整数に変換
    df["weekly_key"] = date_col.dt.strftime("%Y%m%d").astype(int)
    df = df.drop(columns=["date_col"])
    df = df.merge(tickers_master[["ticker", "market"]], on="ticker", how="left")
    return df[["ticker", "weekly_key", "open", "high", "low", "close", "volume", "market"]]


def _attach_monthly_key_and_market(
    df: pd.DataFrame,
    tickers_master: pd.DataFrame,
) -> pd.DataFrame:
    """monthly_key（その月のyyyymm整数）とmarketを付与する。"""
    df = df.copy()
    date_col = pd.to_datetime(df["date_col"])
    # yfinanceの月足のDateは月の1日なのでyyyymm整数に変換
    df["monthly_key"] = (date_col.dt.year * 100 + date_col.dt.month).astype(int)
    df = df.drop(columns=["date_col"])
    df = df.merge(tickers_master[["ticker", "market"]], on="ticker", how="left")
    return df[["ticker", "monthly_key", "open", "high", "low", "close", "volume", "market"]]


def upsert_weekly_to_bq(client: bigquery.Client, df: pd.DataFrame) -> None:
    """DataFrame をweeklyテーブルに UPSERT（MERGE）する。"""
    _upsert_generic(client, df, C.BQ.TBL_WEEKLY, key_cols=("ticker", "weekly_key"))


def upsert_monthly_to_bq(client: bigquery.Client, df: pd.DataFrame) -> None:
    """DataFrame をmonthlyテーブルに UPSERT（MERGE）する。"""
    _upsert_generic(client, df, C.BQ.TBL_MONTHLY, key_cols=("ticker", "monthly_key"))


def _upsert_generic(
    client: bigquery.Client,
    df: pd.DataFrame,
    dest_table: str,
    key_cols: tuple[str, ...],
) -> None:
    """汎用UPSERT（staging経由MERGE）。"""
    if df.empty:
        return

    staging     = f"{dest_table}__staging"
    dest_schema = client.get_table(dest_table).schema
    load_schema = [f for f in dest_schema if f.name in df.columns]

    job_cfg = bigquery.LoadJobConfig(
        write_disposition="WRITE_TRUNCATE",
        schema=load_schema,
    )
    client.load_table_from_dataframe(df, staging, job_config=job_cfg).result()

    all_cols    = list(df.columns)
    update_cols = [c for c in all_cols if c not in key_cols]
    on_clause   = " AND ".join(f"T.{k}=S.{k}" for k in key_cols)
    set_clause  = ", ".join(f"{c}=S.{c}" for c in update_cols)
    ins_cols    = ", ".join(all_cols)
    ins_vals    = ", ".join(f"S.{c}" for c in all_cols)

    merge_sql = f"""
    MERGE `{dest_table}` AS T
    USING `{staging}` AS S
    ON {on_clause}
    WHEN MATCHED     THEN UPDATE SET {set_clause}
    WHEN NOT MATCHED THEN INSERT ({ins_cols}) VALUES ({ins_vals})
    """
    run_sql(client, merge_sql)
    client.delete_table(staging, not_found_ok=True)
    print(f"  MERGE完了 [{dest_table.split('.')[-1]}]: {len(df):,} 行")


# ================================================
#   休止・廃止銘柄の削除
# ================================================
def delete_stale_tickers(client: bigquery.Client) -> None:
    """直近 STALE_LOOKBACK 取引日に更新のない銘柄を daily テーブルから削除する。"""
    sql = f"""
    DECLARE cutoff_date DATE;

    SET cutoff_date = (
      SELECT MIN(trading_date)
      FROM (
        SELECT DISTINCT trading_date
        FROM `{C.BQ.TBL_DAILY}`
        ORDER BY trading_date DESC
        LIMIT {C.FILTER.STALE_LOOKBACK}
      )
    );

    DELETE FROM `{C.BQ.TBL_DAILY}`
    WHERE ticker IN (
      SELECT ticker
      FROM (
        SELECT ticker, MAX(trading_date) AS last_date
        FROM `{C.BQ.TBL_DAILY}`
        GROUP BY ticker
      )
      WHERE last_date < cutoff_date
    );
    """
    run_sql(client, sql)
    print("  休止・廃止銘柄を削除しました。")