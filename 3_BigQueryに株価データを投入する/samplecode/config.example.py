# ================================================
# config.example.py
#   Project / パスなどの共通設定（サンプル）
#
#   実際に使う場合は、このファイルを config.py としてコピーし、
#   ご自身のGCPプロジェクトID・データパスに書き換えてください。
#   config.py は .gitignore で除外している想定です。
# ================================================
from __future__ import annotations
from pathlib import Path

# region ------［パス］------
ROOT_DIR   = Path(__file__).resolve().parents[1]
DATA_DIR   = ROOT_DIR / "data"
SQL_DIR    = ROOT_DIR / "sql_code"
TICKER_CSV = DATA_DIR / "target_tickers.csv"   # "コード","市場" 列を持つCSV（各自用意）
# endregion

# region ------［プロジェクト／データセット／テーブル］------
class BQ:
    PROJECT      = "your-gcp-project-id"    # ← ご自身のGCPプロジェクトIDに置き換え
    LOCATION     = "asia-northeast1"
    DATASET_RAW  = "rawdatas"

    TBL_DAILY    = f"{PROJECT}.{DATASET_RAW}.daily"
    TBL_WEEKLY   = f"{PROJECT}.{DATASET_RAW}.weekly"
    TBL_MONTHLY  = f"{PROJECT}.{DATASET_RAW}.monthly"
# endregion

# region ------［yfinance取得パラメータ］------
class YF:
    PERIOD_BACKFILL   = "8y"    # 初回取得期間
    INTERVAL_DAILY    = "1d"    # 日足
    INTERVAL_WEEKLY   = "1wk"   # 週足
    INTERVAL_MONTHLY  = "1mo"   # 月足
    BATCH_SIZE        = 50      # 1回のyfinance呼び出し銘柄数
    SUFFIX            = ".T"    # 東証サフィックス
# endregion

# region ------［銘柄フィルタ］------
class FILTER:
    STALE_LOOKBACK = 10         # 直近この取引日数に更新なし → 除外
# endregion

# region ------［実行モード］------
class MODE:
    BACKFILL    = "backfill"
    INCREMENTAL = "incremental"
# endregion

# region ------［DDLファイルパス］------
class DDL_DAIRYUPDAING:
    BD                  = SQL_DIR / "dailyupdating"
    RAWDATAS_DAIRY      = BD / "ddl_rawdatas_daily.sql"
    RAWDATAS_WEEKLY     = BD / "ddl_rawdatas_weekly.sql"
    RAWDATAS_MONTHLY    = BD / "ddl_rawdatas_monthly.sql"

    @classmethod
    def DDLS(cls) -> list[Path]:
        return [
            cls.RAWDATAS_DAIRY,
            cls.RAWDATAS_WEEKLY,
            cls.RAWDATAS_MONTHLY,
        ]
# endregion
