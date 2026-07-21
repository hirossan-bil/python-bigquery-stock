# ================================================
# functions_common.py
#   プロジェクト共通のヘルパー（BigQueryクライアント・SQL実行・テーブル準備）
# ================================================
from __future__ import annotations

import sys
from pathlib import Path
from google.cloud import bigquery
from google.cloud.bigquery.table import RowIterator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from configurations import config as C


def _get_client() -> bigquery.Client:
    """ロケーション固定の BigQuery クライアントを返す。"""
    return bigquery.Client(project=C.BQ.PROJECT, location=C.BQ.LOCATION)


def _run_sql(client: bigquery.Client, sql: str) -> RowIterator:
    """SQL を同期実行して結果イテレータを返す。"""
    return client.query(sql).result()


def _ensure_tables(client, ddls) -> None:
    """DDLを流してテーブルを用意する（IF NOT EXISTS）。"""
    for fname in ddls:
        ddl = (fname).read_text(encoding="utf-8")
        _run_sql(client, ddl)
    print("テーブル確認完了（IF NOT EXISTS）")
