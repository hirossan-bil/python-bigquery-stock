# ================================================
# config.example.py
#   Project / 特徴量などの共通設定（サンプル）
#
#   実際に使う場合は、このファイルを config.py としてコピーし、
#   ご自身のGCPプロジェクトIDに書き換えてください。
#   config.py は .gitignore で除外している想定です。
# ================================================
from __future__ import annotations
from pathlib import Path

# region ------［パス］------
ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
SQL_DIR  = ROOT_DIR / "sql_code"
# endregion

# region ------［プロジェクト／データセット／テーブル］------
class BQ:
    PROJECT      = "your-gcp-project-id"    # ← ご自身のGCPプロジェクトIDに置き換え
    LOCATION     = "asia-northeast1"
    DATASET_RAW  = "rawdatas"
    DATASET_FEAT = "features"

    # rawdatas（article-3で作成したテーブルを参照する）
    TBL_DAILY = f"{PROJECT}.{DATASET_RAW}.daily"

    # features
    TBL_FEAT_SMA = f"{PROJECT}.{DATASET_FEAT}.daily_sma"
    TBL_FEAT_EMA = f"{PROJECT}.{DATASET_FEAT}.daily_ema"
# endregion

# region ------［SMA / EMA パラメータ］------
class FEAT:
    SMA_SPANS     = (5, 10, 20, 30, 40, 50, 60)   # SMAの期間
    SMA_THRESHOLD = 100                            # SMAを計算する最小区間長
    EMA_SPANS     = (5, 10, 20, 30, 40, 50, 60)   # EMAの期間
    EMA_THRESHOLD = 100                            # EMAを計算する最小区間長
# endregion

# region ------［DDLファイルパス］------
class DDL_FEATURES:
    BD           = SQL_DIR / "features"
    DAILY_SMA    = BD / "ddl_features_daily_sma.sql"
    DAILY_EMA    = BD / "ddl_features_daily_ema.sql"

    @classmethod
    def DDLS(cls) -> list[Path]:
        return [cls.DAILY_SMA, cls.DAILY_EMA]
# endregion
