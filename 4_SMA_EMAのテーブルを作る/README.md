# article-4: rawdataからのSMA・EMA特徴量計算パイプライン

note記事4「rawdataから特徴量（SMA・EMA）を計算する」に対応するコードです。

[article-3](../article-3)で投入したrawdata（`daily`テーブル）を使って、テクニカル分析の基本パラメータであるSMA（単純移動平均）・EMA（指数平滑移動平均）を計算し、BigQueryの`features`データセットに保存するパイプラインです。

📖 **なぜSQLではなくPythonでEMAを計算するのか、closeが連続する区間（sec_id）の設計思想など、開発の背景はこちらのnote記事で詳しく解説しています！**
👉 [[note記事4はこちら](https://note.com/hirokkuma/n/n7effaeb97913)]

> 💡 **Note:** 本リポジトリは学習・ポートフォリオ目的での公開です。実行を前提とした環境構築手順は簡略化していますが、興味があればコードは自由に参照・流用していただいて構いません。

## ＜ このリポジトリで実証しているスキル ＞

| スキル | 内容 |
|---|---|
| 特徴量エンジニアリング設計 | closeが連続する区間（section）ごとにSMA/EMAを計算し、欠損を跨いだ計算汚染を防ぐ設計 |
| 数値計算の実装力 | 再帰的なEMAを、SMAシード初期化を含めてPythonで正確に実装 |
| データ品質のしきい値設計 | `EMA_THRESHOLD` / `SMA_THRESHOLD`による「検証に耐えうるデータ量」の明示的な線引き |
| Python / pandas | `groupby().transform()`によるticker・区間単位のベクトル化処理、`ewm()`を応用した再帰計算の高速化（Pythonループ比で約160倍） |
| BigQuery / SQL | 特徴量テーブルの列単位`OPTIONS(description=...)`、差分更新ではなく全件洗い替えを選んだ設計判断、実スキーマに基づく明示的な型指定書き込み |
| 設計判断の言語化 | なぜSQLではなくPythonでEMAを計算するのか、技術的な理由を明確に説明できる |

## ＜ 設計のポイント ＞

### 【 SQLではなくPythonでEMAを計算する理由 】

EMAは「前日の計算結果」を使って当日の値を求める再帰的な計算です。SQLが得意とするのは、累積合計のように「確定済みの生データ」から新しい列を導く処理であり、「計算中の新しい列自身の、前の行の値」を参照する処理は苦手です。そのため、EMAの計算だけはBigQuery（SQL）ではなくPython側で行っています。

### 【 EMAの再帰計算をベクトル化する 】

再帰計算というと素直にはPythonのforループになりますが、それでは大量データで遅すぎます。先頭span-1本をNaN、span-1本目にSMAシード、span本目以降に生のcloseを仕込んだ「種」の列を作ってから`Series.ewm(adjust=False)`に渡すことで、「途中からシードを起点に再帰計算する」という挙動をベクトル化したまま実現しています。

```python
def ema_seed(x: pd.Series, span: int) -> pd.Series:
    """区間内の先頭span本のSMAを種に、以降は前日EMAから再帰計算する。"""
    seed = pd.Series(np.nan, index=x.index)
    seed.iloc[span - 1] = x.iloc[:span].mean()    # 最初の値
    seed.iloc[span:]    = x.iloc[span:]           # 2日目以降としてのclose

    return seed.ewm(span=span, adjust=False, min_periods=1).mean()
```

実測では、Pythonループ版に比べて100万行規模で約160倍高速でした（0.18秒 vs 約30秒）。727万行というデータ規模では、この差が現実的に効いてきます。

### 【 sec_id：closeが連続する区間の識別 】

rawdata側で「開場日はあるがOHLCがない」状態に統一済みのデータに対し、closeが途切れずに連続している区間を`sec_id`として識別します。区間をまたいでSMA/EMAが計算されてしまう（＝欠損を挟んで前後の値が混ざる）ことを防ぐための設計です。

```python
def input_section_id(df: pd.DataFrame) -> pd.DataFrame:
    """closeが連続する区間ごとにsec_idを付与する。"""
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
```

### 【 検証に耐えうるデータ量のしきい値化 】

区間長が一定本数（`EMA_THRESHOLD` / `SMA_THRESHOLD`）未満の区間は、特徴量として使わない前提で`used_in_exam_sma` / `used_in_exam_ema`フラグを立てます。ウォームアップ期間（EMAの種を作るのに必要な本数）だけでなく、「特徴量として検証するに耐えうる十分な本数があるか」まで含めて線引きしています。

```python
df_src["used_in_exam_ema"] = (
    df_src[f"ema_{C.FEAT.EMA_SPANS[-1]}"].notna().astype(int)
)
```

### 【 差分更新ではなく、全件洗い替え（TRUNCATE&INSERT）を選んだ理由 】

closeの途中欠損があると、前回close時点のEMA値とSMAシード初期化値が一致しない可能性があります。差分更新（MERGE）にすると、この不整合がじわじわ蓄積するリスクがあるため、特徴量テーブルは毎回全件を計算し直して上書きする設計にしています。

```python
def upsert_feat_to_bq(client: bigquery.Client, df: pd.DataFrame, dest_table: str) -> None:
    """特徴量DataFrameをdest_tableに全件洗い替えする。"""
    dest_schema = client.get_table(dest_table).schema
    load_schema = [f for f in dest_schema if f.name in df.columns]

    job_cfg = bigquery.LoadJobConfig(
        write_disposition="WRITE_TRUNCATE",
        schema=load_schema,
    )
    client.load_table_from_dataframe(df, dest_table, job_config=job_cfg).result()
```

書き込み先テーブルの実スキーマを取得し、DataFrameに存在する列だけに絞って明示的にスキーマ指定しています。pandasの型推論任せの自動スキーマ検出だと、nullable Int64などで型がブレることがあるため、DDLで定義した型に確実に合わせる設計です。

## ＜ ディレクトリ構成 ＞

```
article-4/
├── README.md
├── requirements.txt
├── .gitignore
├── main/
│   └── 260627_02_calc_features.py   # エントリスクリプト
├── functions/
│   ├── functions_common.py          # BigQueryクライアント・共通ヘルパー
│   ├── functions_calc.py            # sec_id（連続区間）の識別ロジック
│   └── functions_features.py        # EMA計算・データ取得・BQ書き込み
├── configurations/
│   └── config.example.py            # 設定サンプル（config.py としてコピーして使用）
└── sql_code/
    └── features/
        ├── ddl_features_daily_sma.sql
        └── ddl_features_daily_ema.sql
```

## ＜ 動作させたい場合（参考） ＞

<details>
<summary>環境構築・実行手順（クリックで展開）</summary>

前提として、[article-3](../article-3)の手順で`rawdatas.daily`テーブルが作成済みであることが必要です。

```bash
pip install -r requirements.txt

# 設定ファイルをコピーして、ご自身のGCPプロジェクトIDに書き換える
cp configurations/config.example.py configurations/config.py
```

```bash
python main/260627_02_calc_features.py
```

</details>

## ＜ 関連リンク ＞

- note記事4（このパイプラインの解説）：[note記事4のURLに差し替え]
- article-3（rawdata取得パイプライン）：[../article-3](../article-3)
- X（進捗発信）：[@HIROSSAN_BIL](https://x.com/HIROSSAN_BIL)

## ＜ 注意事項 ＞

- 本リポジトリはポートフォリオ・技術解説を目的として公開しており、`configurations/config.py`（実際のGCPプロジェクトIDなど）・出力データは含まれていません
- 投資助言を目的としたものではありません