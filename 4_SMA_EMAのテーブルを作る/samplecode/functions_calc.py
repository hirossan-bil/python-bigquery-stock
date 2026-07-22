# ================================================
# functions_calc.py
#   closeが連続する区間（section）を識別するためのヘルパー
# ================================================
from __future__ import annotations

from typing import Union

import numpy as np
import pandas as pd


# ------------------------------------------------
# id を付与する
# ------------------------------------------------
def _set_id(
    valid_strt_points: pd.Series,  # dtype: bool
    valid_sections: pd.Series,  # dtype: bool
    other_val: Union[float, int, str] = np.nan,
) -> pd.Series:
    """bool型のseries に基づいて id を付与する。

    bool型のseries について
        All True
          ├─ 起点になるTrue -> 前のid + 1 にする箇所
          └─ 前のid を引き継ぐ箇所
        False
          └─ id が付与されない箇所

    Args:
        valid_strt_points: 起点になるTrue -> 前のid + 1 にする箇所
        valid_sections: All True
    """
    section_id: pd.Series = valid_strt_points.cumsum().where(
        valid_sections, other=other_val
    )

    return section_id


# ------------------------------------------------
# sec_id を付与する
# ------------------------------------------------
def input_section_id(df: pd.DataFrame) -> pd.DataFrame:
    """closeが連続する区間ごとにsec_idを付与する。

    closeがNaNでなく、かつ前の行のcloseがNaN（または先頭行）である行を
    区間の起点とし、そこから連続してcloseがある間は同じsec_idを
    引き継ぐ。closeがNaNの行にはsec_idを付与しない。
    """
    id_col = "sec_id"
    valid_col = "close"
    groups = df["ticker"]

    df[id_col] = (
        df[valid_col]
        .notna()
        .groupby([groups])
        .transform(lambda x: _set_id(x & (~x.shift(1, fill_value=False)), x))
    )

    return df


# ------------------------------------------------
# ticker, sec_id ごとの長さを計算する
# ------------------------------------------------
def calc_length_of_sectoin_id(df: pd.DataFrame) -> pd.DataFrame:
    """ticker・sec_idごとの区間長（本数）を計算する。"""
    len_col = "len_sec_id"
    valid_col = "close"
    groups = ["ticker", "sec_id"]
    df[len_col] = df.groupby(groups)[valid_col].transform("count")

    return df
