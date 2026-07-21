# article-3: 日本株データ基盤構築：yfinance × BigQuery 差分更新ELTパイプライン


note記事3「手順３：BigQuery に株価データを投入する」に対応するコードです。

データアナリストやクオンツがすぐに分析を始められるよう、東証上場全銘柄（約3,700銘柄・8年分）のクリーンな株価データを自動で蓄積し続けるデータ基盤です。

yfinanceから取得した生のOHLCVデータを、BigQuery上で分析しやすい形（欠損日の補完、異常値の除去など）に整形し、`daily` / `weekly` / `monthly` の3テーブルとして差分更新（UPSERT）するELTパイプラインを実装しています。

📖 **開発の背景や直面した課題（開場日の抜け、異常値問題など）のストーリーは、こちらのnote記事で詳しく解説しています！**
👉 [note記事のURLをここに貼る]

> 💡 **Note:** 本リポジトリは学習・ポートフォリオ目的での公開です。機密情報（GCPプロジェクトID等）はマスクしており、実行環境構築手順は簡略化しています。

## ＜ このリポジトリで実証しているスキル ＞

| スキル | 内容 |
|---|---|
| データ基盤設計（ELT） | yfinance → BigQuery への差分更新型ELTパイプラインを独自設計・実装 |
| BigQuery / SQL | DDL設計（`PARTITION BY` / `CLUSTER BY` / 列単位の`OPTIONS(description=...)`）、staging経由の`MERGE`によるUPSERT |
| バイアス設計 | ルックアヘッドバイアスを避ける`weekly_key` / `monthly_key`の前週・前月参照設計 |
| データ整合性設計 | fullgrid（欠損日NULL補完）構造、異常値（負の株価）の検知とNULL化、休止・廃止銘柄の自動検出・除外 |
| Python | pandasによるバッチ処理・差分検出、yfinance APIのバッチ分割・レート制御 |
| 運用設計 | backfill／incrementalの二段階運用、冪等性を意識したMERGE設計 |

## ＜ 設計のポイント ＞

### 【 OHLCVの異常値対策：負の値をNULLに変換 】

株式分割・併合の調整ミスなどにより、稀に負の株価を返すことがあります。これを未対策のまま下流の分析SQLに流すと、`LOG10()`など正の値を前提とする関数でエラーが起きます。そのため、取得した直後の段階でOHLCの負の値をNULLに変換し、異常値が下流に伝播しないようにしています。

```python
# 負の値をNULLに変換（yfinanceのデータ異常対策）
for col in ["open", "high", "low", "close"]:
    df_t[col] = df_t[col].where(df_t[col] > 0, other=None)
df_t["volume"] = df_t["volume"].where(df_t["volume"] >= 0, other=None)
```

### 【 fullgrid設計：開場日の抜け問題の解消 】

銘柄によって特定の開場日データが存在しないケース（上場廃止・売買停止など）があります。移動平均（SMA/EMA）などの計算を正確に行うため、「全銘柄×全取引日」の完全なグリッドを作成し、データがない日は明示的にNULLとなるようLEFT JOINしています。

```python
# ================================================
# fullgridの構築
# ================================================
all_dates["_key"]   = 1
all_tickers["_key"] = 1
grid = all_tickers.merge(all_dates, on="_key").drop(columns="_key")

# ------------------------------------------------
# OHLCVをLEFT JOIN（欠損日はNULL）
# ------------------------------------------------
df_ohlcv = df[["ticker", "trading_date", "open", "high", "low", "close", "volume"]]
fullgrid = grid.merge(df_ohlcv, on=["ticker", "trading_date"], how="left")
```

### 【 weekly_key / monthly_key：ルックアヘッドバイアスを避ける参照キー設計 】

日足から週足・月足を参照する際、「その週・月がまだ確定していない時点」を参照してしまうルックアヘッドバイアスを避けるため、あえて「前週・前月」を指すキーとして設計しています。

```python
# ================================================
# weekly_keyの生成
# ================================================
def make_weekly_key(date: pd.Series) -> pd.Series:
    """weekly_key を生成する。「その日が属する週の前週」を一意に識別する整数キー。"""
    monday_of_week = date - pd.to_timedelta(date.dt.dayofweek, unit="D")
    prev_monday    = monday_of_week - pd.Timedelta(weeks=1)
    return prev_monday.dt.strftime("%Y%m%d").astype(int)
```

### 【 staging経由MERGEによるUPSERT 】

BigQueryへの書き込みは、いったんstagingテーブルにロードしてから`MERGE`する方式に統一しています。日足・週足・月足で共通のロジックとして関数化することで、テーブルごとの実装差異をなくしています。

```python
# ================================================
# stagingへのロード
# ================================================
job_cfg = bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE", schema=load_schema)
client.load_table_from_dataframe(df, staging, job_config=job_cfg).result()

# ------------------------------------------------
# MERGE実行・staging削除
# ------------------------------------------------
merge_sql = f"""
MERGE `{dest_table}` AS T
USING `{staging}` AS S
ON {on_clause}
WHEN MATCHED     THEN UPDATE SET {set_clause}
WHEN NOT MATCHED THEN INSERT ({ins_cols}) VALUES ({ins_vals})
"""
run_sql(client, merge_sql)
client.delete_table(staging, not_found_ok=True)
```

### 【 休止・廃止銘柄の自動除外 】

直近10取引日に更新のない銘柄（上場廃止・売買停止など）を、`daily`テーブルから自動的に削除しています。

```sql
-- ================================================
-- 直近更新のない銘柄をdailyから削除
-- ================================================
DECLARE cutoff_date DATE;
SET cutoff_date = (
  SELECT MIN(trading_date) FROM (
    SELECT DISTINCT trading_date FROM `rawdatas.daily`
    ORDER BY trading_date DESC LIMIT 10
  )
);

DELETE FROM `rawdatas.daily`
WHERE ticker IN (
  SELECT ticker FROM (
    SELECT ticker, MAX(trading_date) AS last_date
    FROM `rawdatas.daily` GROUP BY ticker
  ) WHERE last_date < cutoff_date
);
```

### 【 BigQuery DDL：列単位でのOPTIONS(description)徹底 】

全テーブル・全カラムに`OPTIONS(description=...)`を付与し、BigQuery上でスキーマを見ただけで各列の意味が分かるようにしています。

```sql
weekly_key  INT64 OPTIONS(description="前週を特定するキー。その日が属する週の前週月曜日のyyyymmdd整数。週足テーブルとのJOINキー。"),
monthly_key INT64 OPTIONS(description="前月を特定するキー。その日が属する月の前月のyyyymm整数。月足テーブルとのJOINキー。"),
```

## ＜ ディレクトリ構成 ＞

```
.
├── main/
│   └── 260627_01_uploading_daily_weekly_monthly_rawdata_daily.py   # エントリスクリプト
├── functions/
│   ├── functions_common.py         # BigQueryクライアント・共通ヘルパー
│   └── functions_dailyupdating.py  # 取得・整形・UPSERTのコアロジック
├── configurations/
│   └── config.example.py           # 設定サンプル（GCP情報などはここに記載）
└── sql_code/
    └── dailyupdating/
        ├── ddl_rawdatas_daily.sql  # カラムごとのOPTIONS(description)を網羅したDDL
        ├── ddl_rawdatas_weekly.sql
        └── ddl_rawdatas_monthly.sql
```

## ＜ 動作させたい場合（参考） ＞

<details>
<summary>環境構築・実行手順（クリックで展開）</summary>

```bash
pip install -r requirements.txt

# 設定ファイルをコピーして、ご自身のGCPプロジェクトIDに書き換える
cp configurations/config.example.py configurations/config.py
```

`data/`フォルダに、`data/README.md`のフォーマットに沿った銘柄マスタCSVを用意してください。

```bash
# 初回：全期間backfill
python main/260627_01_uploading_daily_weekly_monthly_rawdata_daily.py backfill

# 通常運用：差分更新
python main/260627_01_uploading_daily_weekly_monthly_rawdata_daily.py
```

</details>

## ＜ 関連リンク ＞

- note記事3（このパイプラインの解説）：[note記事3のURLに差し替え]
- X（進捗発信）：[@HIROSSAN_BIL](https://x.com/HIROSSAN_BIL)

## ＜ 注意事項 ＞

- 本リポジトリはポートフォリオ・技術解説を目的として公開しており、`configurations/config.py`（実際のGCPプロジェクトIDなど）・銘柄マスタCSV・出力データは含まれていません
- 投資助言を目的としたものではありません