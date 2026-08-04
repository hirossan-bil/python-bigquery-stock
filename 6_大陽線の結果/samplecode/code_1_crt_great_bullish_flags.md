# code_1: 大陽線シグナルのフラグテーブルを作成する

`daily_future_features`（ランダムエントリーの将来損益ベースライン。記事5で作成）に対して、大陽線判定（R×X の全24パターン）の結果を付与したテーブルを作成します。

- 1行 = 1銘柄・1起点日・1(R,X)の組み合わせ（元の1行が R×X=24行に展開される）
- `great_bullish_flag` は 0/1 の両方を保持し、絞り込みは描画側（`plot_utils`）で行う

大陽線の定義（2条件を両方満たす陽線）:
- ① 実体が、当日を含む直近60日間の高値・安値レンジ（2桁繰上げ/繰下げ後）の R% 以上
- ② 実体が、当日を含まない直近4日間の実体最大値の X 倍以上

`R = 5,10,15,20,25,30`（%）、`X = 2,3,4,5`（倍）の24通りを `CROSS JOIN` で一括計算します。

> ⚠️ プロジェクトID等は `your-project` にマスクしています。実行時はご自身のGCPプロジェクトID・データセットに置き換えてください。

```sql
-- ============================================================================
-- 大陽線シグナルのフラグテーブルを作成する
--
-- daily_future_features（ランダムエントリーの将来損益ベースライン）に対し、
-- 大陽線判定（R×X の全24パターン）の結果を付与したテーブル。
-- 1行 = 1銘柄・1起点日・1(R,X)の組み合わせ。great_bullish_flag は 0/1 の両方を
-- 保持する（config.py の col_flag 設計に合わせ、絞り込みは描画側で行う）。
--
-- 大陽線の定義（2条件を両方満たす陽線）：
--   ① 実体が、当日を含む直近60日間の高値・安値レンジ（2桁繰上げ/繰下げ後）の R%以上
--   ② 実体が、当日を含まない直近4日間の実体最大値の X倍以上
-- R = 5,10,15,20,25,30（%）、X = 2,3,4,5（倍）の24通りを CROSS JOIN で一括計算。
-- ============================================================================

CREATE TEMP FUNCTION digit_scale(price FLOAT64) AS (
  POW(10, GREATEST(FLOOR(LOG10(price)) - 1, 0))
);

CREATE TEMP FUNCTION round_up_2digits(price FLOAT64) AS (
  CEIL(price / digit_scale(price)) * digit_scale(price)
);

CREATE TEMP FUNCTION round_down_2digits(price FLOAT64) AS (
  FLOOR(price / digit_scale(price)) * digit_scale(price)
);

CREATE OR REPLACE TABLE `your-project.features.great_bullish_flags`
(
  ticker          STRING  OPTIONS(description="銘柄コード"),
  trading_date    DATE    OPTIONS(description="起点日(signal_date)。エントリーはこの翌営業日の始値"),
  entry_open      FLOAT64 OPTIONS(description="エントリー価格：起点の翌営業日始値 O(t+1)"),

  forward_return_10_pct FLOAT64 OPTIONS(description="N=10 損益率(%) = (O(t+10)/O(t+1)-1)*100。出口は起点から10営業日後の始値"),
  label_10              INT64   OPTIONS(description="N=10 損益率の符号(+1/0/-1)"),
  max_gain_10_pct       FLOAT64 OPTIONS(description="N=10 売却窓(t+2〜t+10)の始値最高での損益率(%)(理想天井)。エントリー当日O(t+1)は売却対象外のため負値も取り得る"),
  gain_next_10_pct      FLOAT64 OPTIONS(description="N=10 最高始値日(t+2〜t+10)の翌営業日始値での損益率(%)(天井を見て翌日売った現実値)"),
  max_loss_10_pct       FLOAT64 OPTIONS(description="N=10 売却窓(t+2〜t+10)の始値最安での損益率(%)(理想底)。エントリー当日O(t+1)は売却対象外のため正値も取り得る"),
  loss_next_10_pct      FLOAT64 OPTIONS(description="N=10 最安始値日(t+2〜t+10)の翌営業日始値での損益率(%)"),

  forward_return_20_pct FLOAT64 OPTIONS(description="N=20 損益率(%) = (O(t+20)/O(t+1)-1)*100"),
  label_20              INT64   OPTIONS(description="N=20 損益率の符号(+1/0/-1)"),
  max_gain_20_pct       FLOAT64 OPTIONS(description="N=20 売却窓(t+2〜t+20)の始値最高での損益率(%)(理想天井)。エントリー当日O(t+1)は売却対象外のため負値も取り得る"),
  gain_next_20_pct      FLOAT64 OPTIONS(description="N=20 最高始値日(t+2〜t+20)の翌営業日始値での損益率(%)"),
  max_loss_20_pct       FLOAT64 OPTIONS(description="N=20 売却窓(t+2〜t+20)の始値最安での損益率(%)(理想底)。エントリー当日O(t+1)は売却対象外のため正値も取り得る"),
  loss_next_20_pct      FLOAT64 OPTIONS(description="N=20 最安始値日(t+2〜t+20)の翌営業日始値での損益率(%)"),

  forward_return_30_pct FLOAT64 OPTIONS(description="N=30 損益率(%) = (O(t+30)/O(t+1)-1)*100"),
  label_30              INT64   OPTIONS(description="N=30 損益率の符号(+1/0/-1)"),
  max_gain_30_pct       FLOAT64 OPTIONS(description="N=30 売却窓(t+2〜t+30)の始値最高での損益率(%)(理想天井)。エントリー当日O(t+1)は売却対象外のため負値も取り得る"),
  gain_next_30_pct      FLOAT64 OPTIONS(description="N=30 最高始値日(t+2〜t+30)の翌営業日始値での損益率(%)"),
  max_loss_30_pct       FLOAT64 OPTIONS(description="N=30 売却窓(t+2〜t+30)の始値最安での損益率(%)(理想底)。エントリー当日O(t+1)は売却対象外のため正値も取り得る"),
  loss_next_30_pct      FLOAT64 OPTIONS(description="N=30 最安始値日(t+2〜t+30)の翌営業日始値での損益率(%)"),

  forward_return_40_pct FLOAT64 OPTIONS(description="N=40 損益率(%) = (O(t+40)/O(t+1)-1)*100"),
  label_40              INT64   OPTIONS(description="N=40 損益率の符号(+1/0/-1)"),
  max_gain_40_pct       FLOAT64 OPTIONS(description="N=40 売却窓(t+2〜t+40)の始値最高での損益率(%)(理想天井)。エントリー当日O(t+1)は売却対象外のため負値も取り得る"),
  gain_next_40_pct      FLOAT64 OPTIONS(description="N=40 最高始値日(t+2〜t+40)の翌営業日始値での損益率(%)"),
  max_loss_40_pct       FLOAT64 OPTIONS(description="N=40 売却窓(t+2〜t+40)の始値最安での損益率(%)(理想底)。エントリー当日O(t+1)は売却対象外のため正値も取り得る"),
  loss_next_40_pct      FLOAT64 OPTIONS(description="N=40 最安始値日(t+2〜t+40)の翌営業日始値での損益率(%)"),

  R                   INT64 OPTIONS(description="大陽線判定パラメータ①：実体が、当日を含む直近60日レンジ(2桁繰上げ/繰下げ後)に対して占める割合のしきい値(%)。5/10/15/20/25/30のいずれか"),
  X                   INT64 OPTIONS(description="大陽線判定パラメータ②：実体が、当日を含まない直近4日間の実体最大値の何倍以上かのしきい値。2/3/4/5のいずれか"),
  great_bullish_flag  INT64 OPTIONS(description="指定のR・Xの組み合わせで大陽線条件を満たすか(1=満たす、0=満たさない)。0/1いずれの行も保持しており、絞り込みは描画側で行う")
)
PARTITION BY trading_date
CLUSTER BY ticker, R, X
OPTIONS(
  description="daily_future_features（ランダムエントリーの将来損益ベースライン）に、大陽線シグナル判定(R×X全24パターン)を付与したテーブル。1行=1銘柄・1起点日・1(R,X)組み合わせで、daily_future_featuresの1行がR×X=24行に展開される。大陽線の定義：①実体が当日を含む直近60日高安レンジ(2桁繰上げ/繰下げ後)のR%以上、かつ②実体が当日を含まない直近4日間の実体最大値のX倍以上、を満たす陽線。great_bullish_flagは0/1両方を保持し、絞り込みはBigQuery側ではなく描画側(plot_utils)で行う想定。"
);

INSERT INTO `your-project.features.great_bullish_flags`
(
  ticker, trading_date, entry_open,
  forward_return_10_pct, label_10, max_gain_10_pct, gain_next_10_pct, max_loss_10_pct, loss_next_10_pct,
  forward_return_20_pct, label_20, max_gain_20_pct, gain_next_20_pct, max_loss_20_pct, loss_next_20_pct,
  forward_return_30_pct, label_30, max_gain_30_pct, gain_next_30_pct, max_loss_30_pct, loss_next_30_pct,
  forward_return_40_pct, label_40, max_gain_40_pct, gain_next_40_pct, max_loss_40_pct, loss_next_40_pct,
  R, X, great_bullish_flag
)

WITH
  base AS (
    SELECT
      ticker, trading_date,
      open, high, low, close,
      CASE WHEN close - open > 0 THEN 1 ELSE 0 END  AS is_bullish,
      ABS(close - open)                             AS body,
      ARRAY_AGG(high)               OVER w_60       AS array_highs,
      ARRAY_AGG(low)                OVER w_60       AS array_lows,
      ARRAY_AGG(ABS(close - open))  OVER w_04       AS array_bodies
    FROM `your-project.rawdatas.daily`
    WINDOW
      w_60 AS (PARTITION BY ticker ORDER BY trading_date ROWS BETWEEN 59 PRECEDING AND CURRENT ROW),
      w_04 AS (PARTITION BY ticker ORDER BY trading_date ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING)
  ),

  -- 当日を含まない直近4日の実体の最大を求める
  body_param AS (
    SELECT
      ticker, trading_date,
      (SELECT MAX(b) FROM UNNEST(array_bodies) b) AS max_body
    FROM base
  ),

  -- 当日を含む60日の最大と最小とを求める
  crude_range AS (
    SELECT
      ticker, trading_date,
      (SELECT MAX(h) FROM UNNEST(array_highs) h) AS max_high,
      (SELECT MIN(l) FROM UNNEST(array_lows)  l) AS min_low
    FROM base
  ),

  -- 当日を含む60日の最大値の2桁繰上げと最小値の2桁繰下げとの差を求める
  scale_chart AS (
    SELECT
      ticker, trading_date,
      round_up_2digits(max_high) - round_down_2digits(min_low) AS scale
    FROM crude_range
  ),

  -- scaleに対する比率(R%)と、直近4日の最大実体に対する比率(X倍)とをCROSS JOIN
  param AS (
    SELECT
      R_pct  AS R,
      X_mult AS X
    FROM UNNEST([5, 10, 15, 20, 25, 30]) AS R_pct
    CROSS JOIN UNNEST([2, 3, 4, 5])      AS X_mult
  ),

  -- baseにscale等を結合。60日間全てに値が入っている行のみ抽出。縦持ち。
  with_scale_bodies AS (
    SELECT
      b.ticker, b.trading_date,
      b.is_bullish,
      b.body,
      bp.max_body, p.X,
      s.scale, p.R
    FROM base b
    LEFT JOIN scale_chart s USING (ticker, trading_date)
    LEFT JOIN body_param  bp USING (ticker, trading_date)
    CROSS JOIN param p
    WHERE ARRAY_LENGTH(b.array_highs) >= 60
      AND (SELECT LOGICAL_AND(o IS NOT NULL) FROM UNNEST(b.array_highs) AS o)
  ),

  -- 各R, Xに基づいてフラグを立てる。縦持ち。
  calc_flag AS (
    SELECT
      ticker, trading_date,
      X, R,
      CASE
        WHEN
          is_bullish = 1
          AND body >= scale    * (R / 100)
          AND body >= max_body * X
        THEN 1
        ELSE 0
      END AS great_bullish_flag
    FROM with_scale_bodies
  )

SELECT
  f.ticker, f.trading_date, f.entry_open,
  f.forward_return_10_pct, f.label_10, f.max_gain_10_pct, f.gain_next_10_pct, f.max_loss_10_pct, f.loss_next_10_pct,
  f.forward_return_20_pct, f.label_20, f.max_gain_20_pct, f.gain_next_20_pct, f.max_loss_20_pct, f.loss_next_20_pct,
  f.forward_return_30_pct, f.label_30, f.max_gain_30_pct, f.gain_next_30_pct, f.max_loss_30_pct, f.loss_next_30_pct,
  f.forward_return_40_pct, f.label_40, f.max_gain_40_pct, f.gain_next_40_pct, f.max_loss_40_pct, f.loss_next_40_pct,
  c.R, c.X, c.great_bullish_flag
FROM `your-project.features.daily_future_features` f
JOIN calc_flag c USING (ticker, trading_date)
```

## 補足：陽線判定の1行

大陽線判定の起点になっているのが、実体の符号を見る次の1行です。

```sql
CASE WHEN close - open > 0 THEN 1 ELSE 0 END AS is_bullish
```

`close - open > 0`（終値が始値より上）なら陽線として `1`、そうでなければ `0`。この `is_bullish = 1` を大陽線の2条件（R条件・X条件）と `AND` で結んでいます。
