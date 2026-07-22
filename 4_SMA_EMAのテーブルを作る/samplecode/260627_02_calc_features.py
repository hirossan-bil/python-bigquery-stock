# ================================================
# 260627_02_calc_features.py
#   rawdata から特徴量を計算する。
#   特徴量：
#   - 単純移動平均(SMA(n))
#       n = 5, 10, 20, 30, 40, 50, 60 とする。
#       データの一貫性を持たせるために close が100本以上連続している区間ごとに集計する。
#       -- データの一貫性
#           --- 1行(ticker, trading_date)内に全てのSMA(n)が入力されている。
#               SMA(5)はあるけど、SMA(60)以降の計算が不適(当日を含む60日以内に何らかの原因によりclose が欠損する)場合は、その行を除外すべきである。
#               よって、close がSMA(60)の計算ができる期間(当日を含む60日)連続していれば、1行内に全てのSMA(n)が入力される。
#           --- SMA(n) 線を特徴量として検討するに耐えうるだけのデータ量を備えている。
#               ゴールデンクロスの検証では、前日のSMA(n)が欠損していると計算することができない。
#               よって、SMA(n)もある程度連続していなければ、特徴量として検討することができない。先ほどはclose の連続性について述べた。
#               そこで、SMA(n)が当日を含む40日連続していれば、SMA(n) 線を特徴量として検討するに耐えうるだけのデータ量としてみなすことができるとする。
#   - 指数平滑移動平均(EMA(n))
#       n = 5, 10, 20, 30, 40, 50, 60 とする。
#       データの一貫性を持たせるために close が100本以上連続している区間ごとに集計する。
#       -- データの一貫性
#           --- 1行(ticker, trading_date)内に全てのEMA(n)が入力されている。
#               上記SMA(n) の理由と同じである。
#           --- EMA(n) 線を特徴量として検討するに耐えうるだけのデータ量を備えている。
#               上記SMA(n) の理由と同じである。
#           --- 初期値の計算
#               指数平滑移動平均線の最初の値は、SMA(n)（n日間の終値の単純平均）とする。
#               2日目以降は、前日EMA + 平滑化定数α×（当日終値 - 前日EMA）で計算する。
#               平滑化定数α = 2 ÷（n+1）
#
#   実行方法:
#       python 260627_02_calc_features.py
#
#   処理の流れ:
#       【 常に全件処理（洗い替え）を行う 】
#           - close の途中欠損があると、前回close時点のEMA値とSMAシード初期化値が
#             一致しない可能性があるため、差分更新（incremental）は行わない。
#           - 毎回 rawdatas.daily を全件取得し、区間ID・区間長を再計算した上で
#             SMA・EMAを計算し直し、features配下の2テーブルを
#             TRUNCATE & INSERT（全件洗い替え）する。
#       【 処理ステップ 】
#           - BigQuery からrawdata(daily) を全件取得する
#           - ticker ごとに区間ID(sec_id)を定める
#               - 今のclose がNaN でなく、かつ前のclose がNaN が起点になる
#               - その起点の累積和を入力する
#               - close がNaNの行の区間IDはNaNにする
#           - ticker, 区間ID ごとの区間長(len_sec_id)を求める
#           - 区間長が閾値(EMA_THRESHOLD)以上の区間についてEMA(n)を計算する
#               - 初期値はSMA(n)、2日目以降は前日EMAから再帰計算する
#           - 区間長が閾値(SMA_THRESHOLD)以上の区間についてSMA(n)を計算する
#           - 各特徴量について、検証対象として使用できるかどうかのフラグ
#             (used_in_exam_sma / used_in_exam_ema)を立てる
#               - ウォームアップ期間や区間長不足を排除する目的
#           - 特徴量の列を分けて、それぞれをBQ にTRUNCATE&INSERTする
# ================================================
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from configurations import config as C
from functions import functions_common as FC
from functions import functions_calc as FCALC
from functions import functions_features as FF


# ================================================
#   backfill
# ================================================
def run_backfill(client) -> None:
    """全履歴からSMA・EMAを計算して書き込む（全件洗い替え）。"""
    print("=== backfill 開始 ===")

    # --------------------------------------------
    # 【 テーブルを作成する 】
    # --------------------------------------------
    FC._ensure_tables(client, C.DDL_FEATURES.DDLS())

    # --------------------------------------------
    # 【 rawdata を全件取得する 】
    # --------------------------------------------
    print("  rawdatas.daily から全履歴を読み込み中...")
    df_src = FF.read_source_for_features(client)
    if df_src.empty:
        print("  ソースデータなし。終了。")
        return
    print(f"  読み込み行数: {len(df_src):,}")

    # --------------------------------------------
    # 【 section id を付与する 】
    # --------------------------------------------
    col_sec_id = "sec_id"
    df_src = df_src.pipe(FCALC.input_section_id)
    df_src[col_sec_id] = df_src[col_sec_id].astype("Int64")

    # --------------------------------------------
    # 【 ticker, section id ごとの長さを取得する 】
    # --------------------------------------------
    col_len_sec_id = "len_sec_id"
    df_src = df_src.pipe(FCALC.calc_length_of_sectoin_id)
    df_src[col_len_sec_id] = df_src[col_len_sec_id].astype("Int64")

    # --------------------------------------------
    # 【 EMA(n) の計算をする 】
    # --------------------------------------------
    print("  EMA(n) を計算します...")

    # ［ ticker, section id ごとに EMA(n) と EMA(n)_pct を計算する ］
    calc_df = df_src[df_src[col_len_sec_id] >= C.FEAT.EMA_THRESHOLD].copy()

    for span in C.FEAT.EMA_SPANS:
        col_ema = f"ema_{span}"
        col_pct = f"ema_{span}_pct"

        calc_df[col_ema] = (
            calc_df
            .groupby(["ticker", col_sec_id])["close"]
            .transform(lambda x: FF.ema_seed(x, span))
        )
        # ema が NaN なら除算結果も NaN になるので条件分岐不要
        calc_df[col_pct] = calc_df[col_ema] / calc_df["close"]

    ema_join_cols = [
        c
        for span in C.FEAT.EMA_SPANS
        for c in (f"ema_{span}", f"ema_{span}_pct")
    ]
    df_src = df_src.join(calc_df[ema_join_cols])

    df_src["used_in_exam_ema"] = (
        df_src[f"ema_{C.FEAT.EMA_SPANS[-1]}"].notna().astype(int)
    )
    print("  EMA(n) を計算しました...")

    # --------------------------------------------
    # 【 SMA(n) を計算する 】
    # --------------------------------------------
    print("  SMA(n) を計算します...")
    calc_df = df_src[df_src[col_len_sec_id] >= C.FEAT.SMA_THRESHOLD].copy()

    for span in C.FEAT.SMA_SPANS:
        calc_df[f"sma_{span}"] = (
            calc_df
            .groupby(["ticker", col_sec_id])["close"]
            .transform(lambda x: x.rolling(window=span, min_periods=span).mean())
        )

    df_src = df_src.join(
        calc_df[[f"sma_{span}" for span in C.FEAT.SMA_SPANS]]
    )

    df_src["used_in_exam_sma"] = (
        df_src[f"sma_{C.FEAT.SMA_SPANS[-1]}"].notna().astype(int)
    )
    print("  SMA(n) を計算しました...")

    # --------------------------------------------
    # 【 BigQuery へ書き込む 】
    # --------------------------------------------
    print("  BigQuery へ書き込み中...")

    sma_cols = (
        ["ticker", "trading_date"]
        + [f"sma_{span}" for span in C.FEAT.SMA_SPANS]
        + ["used_in_exam_sma"]
        + [col_sec_id, col_len_sec_id]
    )
    ema_cols = (
        ["ticker", "trading_date"]
        + [c for span in C.FEAT.EMA_SPANS for c in (f"ema_{span}", f"ema_{span}_pct")]
        + ["used_in_exam_ema"]
        + [col_sec_id, col_len_sec_id]
    )

    FF.upsert_feat_to_bq(client, df_src[sma_cols], C.BQ.TBL_FEAT_SMA)
    FF.upsert_feat_to_bq(client, df_src[ema_cols], C.BQ.TBL_FEAT_EMA)

    print("=== backfill 完了 ===")


# ================================================
#   メイン処理
# ================================================
def main() -> int:
    client = FC._get_client()
    run_backfill(client)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
