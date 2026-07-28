# 汎用テーブル `daily_future_features` を作成する

ランダムエントリー（シグナル不問）を前提に、各銘柄・各日を起点として「翌営業日始値 O(t+1) で買った場合の将来損益」を計算し、`daily_future_features` テーブルとして保存します。

- `forward_return_N_pct` : N営業日後の始値で売った損益率（最終損益）
- `max_gain_N_pct` / `gain_next_N_pct` : 売却窓 t+2〜t+N の始値最高での損益率（理想天井）と、その翌営業日始値での実現損益率
- `max_loss_N_pct` / `loss_next_N_pct` : 売却窓 t+2〜t+N の始値最安での損益率（理想底）と、その翌営業日始値での実現損益率

買値 O(t+1) と同時刻には売れないため、最高／最安の探索窓はエントリー当日を除いた **t+2〜t+N** に限定しています。この定義により、理想天井は負にも、理想底は正にもなり得ます。

```googlesql
-- ============================================================================
-- ランダムエントリーによる損益率の計算を行う
--
-- 基準の価格を「その日の翌日のopen」= O(t+1) とし、その日からN日後の価格に基づく損益率を計算する。
-- その日から t+2〜t+N の間でopenが最も高い場合の損益率（＝最大利益／理想天井）
-- その日から t+2〜t+N の間での最大利益が得られた日の翌日のopenに基づく損益率
-- その日から t+2〜t+N の間でopenが最も小さい場合の損益率（＝最大損失／理想底）
-- その日から t+2〜t+N の間での最大損失が得られた日の翌日のopenに基づく損益率
-- を計算する。
--   ※ 買値 O(t+1) と同時刻には売れないため、売却可能日を t+2 以降に限定する。
--     これにより理想天井は負にもなり得る（買った翌日以降ずっと建値割れなら max_gain < 0）。
-- N = 10, 20, 30, 40のそれぞれで行う。
-- 41営業日先までのopenが全てNOT NULLである行のみを抽出する
--   （新規上場前・上場廃止後などでopenがNULLの日を1日でも含む行は除外する。
--     これにより、N=10〜N=40のどの列で見ても対象行数が一致する）。
-- ============================================================================
CREATE OR REPLACE TABLE `your-project.features.daily_future_features`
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
  loss_next_40_pct      FLOAT64 OPTIONS(description="N=40 最安始値日(t+2〜t+40)の翌営業日始値での損益率(%)")
)
PARTITION BY trading_date
CLUSTER BY ticker
OPTIONS(
  description="ランダムエントリー(シグナル不問)の将来損益ベースライン。各行=各銘柄・各日を起点とし、翌営業日始値O(t+1)で買い、N=10/20/30/40営業日後の始値で売った場合の損益率(%)を記録。max_gain/max_lossは売却窓(t+2〜t+N)内の始値最高/最安、gain_next/loss_nextはその翌営業日始値での実現損益率(%)。買値O(t+1)と同時刻には売れないため、最高/最安の探索窓はエントリー当日を除いたt+2〜t+N。損益率は小数第2位で丸め。起点から41営業日先までのopenが全てNOT NULLである行のみ対象。"
);

INSERT INTO `your-project.features.daily_future_features`
(
  ticker, trading_date, entry_open,
  forward_return_10_pct, label_10, max_gain_10_pct, gain_next_10_pct, max_loss_10_pct, loss_next_10_pct,
  forward_return_20_pct, label_20, max_gain_20_pct, gain_next_20_pct, max_loss_20_pct, loss_next_20_pct,
  forward_return_30_pct, label_30, max_gain_30_pct, gain_next_30_pct, max_loss_30_pct, loss_next_30_pct,
  forward_return_40_pct, label_40, max_gain_40_pct, gain_next_40_pct, max_loss_40_pct, loss_next_40_pct
)

WITH base AS (
  SELECT
    ticker,
    trading_date,
    ARRAY_AGG(open) OVER (
      PARTITION BY ticker ORDER BY trading_date
      ROWS BETWEEN 1 FOLLOWING AND 41 FOLLOWING
    ) AS fut
  FROM `your-project.rawdatas.daily`
)
SELECT
  ticker,
  trading_date,
  fut[SAFE_OFFSET(0)] AS entry_open,

  -- ===== N = 10 （売却窓 k=1..9 → t+2〜t+10）=====
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET(9)],  fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS forward_return_10_pct,
  CAST(SIGN(SAFE_DIVIDE(fut[SAFE_OFFSET(9)], fut[SAFE_OFFSET(0)]) - 1) AS INT64) AS label_10,
  ROUND((SAFE_DIVIDE((SELECT MAX(o) FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 9), fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS max_gain_10_pct,
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET((SELECT ARRAY_AGG(k ORDER BY o DESC, k LIMIT 1)[OFFSET(0)] FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 9) + 1)], fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS gain_next_10_pct,
  ROUND((SAFE_DIVIDE((SELECT MIN(o) FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 9), fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS max_loss_10_pct,
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET((SELECT ARRAY_AGG(k ORDER BY o ASC,  k LIMIT 1)[OFFSET(0)] FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 9) + 1)], fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS loss_next_10_pct,

  -- ===== N = 20 （売却窓 k=1..19 → t+2〜t+20）=====
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET(19)], fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS forward_return_20_pct,
  CAST(SIGN(SAFE_DIVIDE(fut[SAFE_OFFSET(19)], fut[SAFE_OFFSET(0)]) - 1) AS INT64) AS label_20,
  ROUND((SAFE_DIVIDE((SELECT MAX(o) FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 19), fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS max_gain_20_pct,
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET((SELECT ARRAY_AGG(k ORDER BY o DESC, k LIMIT 1)[OFFSET(0)] FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 19) + 1)], fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS gain_next_20_pct,
  ROUND((SAFE_DIVIDE((SELECT MIN(o) FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 19), fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS max_loss_20_pct,
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET((SELECT ARRAY_AGG(k ORDER BY o ASC,  k LIMIT 1)[OFFSET(0)] FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 19) + 1)], fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS loss_next_20_pct,

  -- ===== N = 30 （売却窓 k=1..29 → t+2〜t+30）=====
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET(29)], fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS forward_return_30_pct,
  CAST(SIGN(SAFE_DIVIDE(fut[SAFE_OFFSET(29)], fut[SAFE_OFFSET(0)]) - 1) AS INT64) AS label_30,
  ROUND((SAFE_DIVIDE((SELECT MAX(o) FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 29), fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS max_gain_30_pct,
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET((SELECT ARRAY_AGG(k ORDER BY o DESC, k LIMIT 1)[OFFSET(0)] FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 29) + 1)], fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS gain_next_30_pct,
  ROUND((SAFE_DIVIDE((SELECT MIN(o) FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 29), fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS max_loss_30_pct,
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET((SELECT ARRAY_AGG(k ORDER BY o ASC,  k LIMIT 1)[OFFSET(0)] FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 29) + 1)], fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS loss_next_30_pct,

  -- ===== N = 40 （売却窓 k=1..39 → t+2〜t+40）=====
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET(39)], fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS forward_return_40_pct,
  CAST(SIGN(SAFE_DIVIDE(fut[SAFE_OFFSET(39)], fut[SAFE_OFFSET(0)]) - 1) AS INT64) AS label_40,
  ROUND((SAFE_DIVIDE((SELECT MAX(o) FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 39), fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS max_gain_40_pct,
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET((SELECT ARRAY_AGG(k ORDER BY o DESC, k LIMIT 1)[OFFSET(0)] FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 39) + 1)], fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS gain_next_40_pct,
  ROUND((SAFE_DIVIDE((SELECT MIN(o) FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 39), fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS max_loss_40_pct,
  ROUND((SAFE_DIVIDE(fut[SAFE_OFFSET((SELECT ARRAY_AGG(k ORDER BY o ASC,  k LIMIT 1)[OFFSET(0)] FROM UNNEST(fut) o WITH OFFSET k WHERE k BETWEEN 1 AND 39) + 1)], fut[SAFE_OFFSET(0)]) - 1) * 100, 2) AS loss_next_40_pct

FROM base
WHERE ARRAY_LENGTH(fut) >= 41
  AND (SELECT LOGICAL_AND(o IS NOT NULL) FROM UNNEST(fut) AS o)
```
