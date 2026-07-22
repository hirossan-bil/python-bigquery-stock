# ================================================
# functions_features.py
#   特徴量計算（SMA/EMA）用のヘルパー
#   - read_source_for_features : rawdatas.daily から特徴量計算の元データを取得
#   - ema_seed                 : SMAシード＋pandas.ewmによるEMA計算
#   - upsert_feat_to_bq        : 特徴量テーブルへの全件洗い替え書き込み
# ================================================
from __future__ import annotations

import numpy as np
import pandas as pd
from google.cloud import bigquery

from configurations import config as C


# ------------------------------------------------
# rawdata の取得
# ------------------------------------------------
def read_source_for_features(
    client: bigquery.Client,
    since_date: str | None = None,
) -> pd.DataFrame:
    """features計算用にrawdatas.dailyからticker,trading_date,closeを取得する。

    Args:
        client: BigQueryクライアント。
        since_date: その日付以降の行のみを取得する。
            backfillなら入力不要である。incrementalであれば入力する。

    Returns:
        ticker, trading_date, close を持つ DataFrame が返る。
        このとき、ticker, trading_date昇順に並べて返る。
        closeがNULLの行（fullgridの欠損日）もそのまま含む。
    """
    # ［ since_date が渡されている場合の WHERE 句を作成する ］
    where_date = (
        f"WHERE trading_date > DATE('{since_date}')"
        if since_date
        else ""
    )

    # ［ クエリを作成する ］
    sql = f"""
    SELECT ticker, trading_date, close
    FROM `{C.BQ.TBL_DAILY}`
    {where_date}
    ORDER BY ticker, trading_date
    """

    # ［ クエリに従ってデータフレームを読み込む ］
    #   - trading_date の型を日付に変換する
    df = client.query(sql).result().to_dataframe()
    df["trading_date"] = pd.to_datetime(df["trading_date"])

    return df


# ------------------------------------------------
# EMA(n) を計算する
#   - 長さについて閾値を設け、その閾値以上のidについて計算する
#   - 指数平滑移動平均線の計算について(OANDA証券, テクニカル分析解説より)
#       - 最初の値：SMA(n)
#       - 2日目以降：前日EMA+平滑化定数α×（当日終値-前日EMA）
#           平滑化定数α＝2÷（n+1）
# ------------------------------------------------
def ema_seed(x: pd.Series, span: int) -> pd.Series:
    """区間内の先頭span本のSMAを種に、以降は前日EMAから再帰計算する。

    Args:
        x: 基本はcloseの値が入ったシリーズ。

    Note:
        Pythonループではなく`Series.ewm(adjust=False)`に計算を委譲している。
        先頭span-1本をNaN、span-1本目にSMAシード、span本目以降に生のclose
        を仕込んだ series を作ってからewmに渡すことで、「span-1本目まではシード、
        それ以降は前日EMAから再帰計算」という挙動をベクトル化したまま実現できる。
        Pythonの逐次ループに比べて、100万行規模で約160倍高速（実測: 0.18秒 vs 約30秒）。
    """
    seed = pd.Series(np.nan, index=x.index)
    seed.iloc[span - 1] = x.iloc[:span].mean()    # 最初の値
    seed.iloc[span:]    = x.iloc[span:]           # 2日目以降としてのclose

    return seed.ewm(span=span, adjust=False, min_periods=1).mean()


# ------------------------------------------------
# 特徴量テーブルへの書き込み（全件洗い替え）
# ------------------------------------------------
def upsert_feat_to_bq(
    client: bigquery.Client,
    df: pd.DataFrame,
    dest_table: str,
) -> None:
    """特徴量DataFrameをdest_tableに全件洗い替えする。

    close の途中欠損があると、前回close時点のEMA値とSMAシード初期化値が
    一致しない可能性があるため、特徴量は差分更新（MERGE）ではなく、
    毎回全件で計算し直して上書きする。

    書き込み先テーブルの実スキーマを取得し、DataFrameに存在する列だけに
    絞って明示的にスキーマ指定することで、pandasの型推論に依存した
    自動スキーマ検出のブレを防いでいる。
    """
    if df.empty:
        return

    dest_schema = client.get_table(dest_table).schema
    load_schema = [f for f in dest_schema if f.name in df.columns]

    job_cfg = bigquery.LoadJobConfig(
        write_disposition="WRITE_TRUNCATE",
        schema=load_schema,
    )
    client.load_table_from_dataframe(df, dest_table, job_config=job_cfg).result()
    print(f"  TRUNCATE&INSERT完了 [{dest_table.split('.')[-1]}]: {len(df):,} 行")