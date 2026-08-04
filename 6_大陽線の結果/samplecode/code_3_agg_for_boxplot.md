# code_3: 大陽線シグナルの損益率分布（箱ひげ・バイオリン用 boxplot 集計）

ヒストグラム用（code_2）と同じく `great_bullish_flags` を UNPIVOT し、`R, X, great_bullish_flag` を `GROUP BY` に追加しています。こちらは五数要約（`whislo`/`q1`/`med`/`q3`/`whishi`）と平均 `mean_v` を計算します。クリップ範囲は `params` CTE で一元管理しています。

> 📌 **記事6での重要ポイント**
> この `mean_v` は `clip_min`〜`clip_max`（-100〜200）でクリップした上での平均です。`forward_return`（比較的対称）はこの範囲でほぼ問題ありませんが、`max_gain`（右に長く裾を引く）は、可視化ノートブックのヒートマップ側で使う `CLIP_HIST(-50, 50)` の範囲だと裾が落ちて平均が過小評価されます。そのため可視化ノートブックでは、`max_gain`/`max_loss` の平均だけ **この boxplot CSV の `mean_v`（裾込み）** を使う設計にしています（詳細は README の「ハマりどころ」参照）。

出力列は `config.py` の `GREATBULLISH.col_pattern`（`'rate_pattern'`）に合わせています。

> ⚠️ プロジェクトID等は `your-project` にマスクしています。

```sql
-- ============================================================================
-- 大陽線シグナルの損益率分布（箱ひげ・バイオリン用 boxplot 集計）
--
-- ヒストグラム用（agg_for_histgram.sql）と同じく、
-- great_bullish_flags を UNPIVOT して R, X, great_bullish_flag を
-- そのまま GROUP BY に追加している。クリップ範囲は params CTE で一元管理。
--
-- 出力列は config.py の GREATBULLISH.col_pattern（'rate_pattern'）に合わせている。
-- ============================================================================
WITH
params AS (
  SELECT
    -100 AS clip_min,
     200 AS clip_max
),
balance AS (
  SELECT
    R, X, great_bullish_flag,
    forward_return_10_pct, max_gain_10_pct, gain_next_10_pct, max_loss_10_pct, loss_next_10_pct,
    forward_return_20_pct, max_gain_20_pct, gain_next_20_pct, max_loss_20_pct, loss_next_20_pct,
    forward_return_30_pct, max_gain_30_pct, gain_next_30_pct, max_loss_30_pct, loss_next_30_pct,
    forward_return_40_pct, max_gain_40_pct, gain_next_40_pct, max_loss_40_pct, loss_next_40_pct
  FROM `your-project.features.great_bullish_flags`
),
unpivoted AS (
  SELECT
    R, X, great_bullish_flag,
    pattern AS rate_pattern,
    rate
  FROM balance
  UNPIVOT(rate FOR pattern IN (
    forward_return_10_pct, max_gain_10_pct, gain_next_10_pct, max_loss_10_pct, loss_next_10_pct,
    forward_return_20_pct, max_gain_20_pct, gain_next_20_pct, max_loss_20_pct, loss_next_20_pct,
    forward_return_30_pct, max_gain_30_pct, gain_next_30_pct, max_loss_30_pct, loss_next_30_pct,
    forward_return_40_pct, max_gain_40_pct, gain_next_40_pct, max_loss_40_pct, loss_next_40_pct
  ))
)
SELECT
  rate_pattern, R, X, great_bullish_flag,
  COUNT(*)                                                                         AS n_total,
  COUNTIF(rate BETWEEN p.clip_min AND p.clip_max)                                  AS n_clipped,
  ((COUNT(*) - COUNTIF(rate BETWEEN p.clip_min AND p.clip_max)) / COUNT(*)) * 100  AS outer_rate,
  MAX(IF(rate > p.clip_max, rate, NULL))                                           AS outer_max,
  MIN(IF(rate < p.clip_min, rate, NULL))                                           AS outer_min,
  MIN(IF(rate BETWEEN p.clip_min AND p.clip_max, rate, NULL))                      AS whislo,
  APPROX_QUANTILES(IF(rate BETWEEN p.clip_min AND p.clip_max, rate, NULL), 4)[OFFSET(1)] AS q1,
  APPROX_QUANTILES(IF(rate BETWEEN p.clip_min AND p.clip_max, rate, NULL), 4)[OFFSET(2)] AS med,
  APPROX_QUANTILES(IF(rate BETWEEN p.clip_min AND p.clip_max, rate, NULL), 4)[OFFSET(3)] AS q3,
  MAX(IF(rate BETWEEN p.clip_min AND p.clip_max, rate, NULL))                      AS whishi,
  AVG(IF(rate BETWEEN p.clip_min AND p.clip_max, rate, NULL))                      AS mean_v
FROM unpivoted
CROSS JOIN params AS p
GROUP BY rate_pattern, R, X, great_bullish_flag
ORDER BY rate_pattern, R, X, great_bullish_flag
```
