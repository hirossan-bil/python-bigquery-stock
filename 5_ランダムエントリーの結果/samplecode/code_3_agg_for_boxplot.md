# 箱ひげ図・バイオリンプロット用の boxplot テーブルを作成する

`daily_future_features` を UNPIVOT し、損益率の種類（`pattern`）ごとに5数要約（whislo / Q1 / 中央値 / Q3 / whishi）と平均・外れ値情報を集計します。このCSVをローカルに渡して箱ひげ図・バイオリンプロットを描画します。

クリップ範囲（`clip_min` / `clip_max`）は `params` CTE で一元管理しています。範囲外に出たデータは `outer_*` として別途集計し、ひげ（whislo / whishi）はクリップ範囲内の最小・最大で算出しています。

```googlesql
-- ============================================================================
-- ランダムエントリーの損益率分布（箱ひげ・バイオリン用 boxplot 集計）
--
-- daiyousen版から、シグナルフラグ関連の層（flag CTE / base_daiyousen CTE /
-- flag_unpivoted でのフラグ展開）を除去。daily_future_features はシグナル
-- 不問（＝ランダムエントリー）の将来損益なので、フラグとのJOINは不要。
--
-- 出力列は config.py の RANDOM.col_pattern（'pattern'）に合わせている。
-- ============================================================================
WITH
params AS (
  SELECT
    -100 AS clip_min,
     200 AS clip_max
),
balance AS (
  SELECT
    forward_return_10_pct, max_gain_10_pct, gain_next_10_pct, max_loss_10_pct, loss_next_10_pct,
    forward_return_20_pct, max_gain_20_pct, gain_next_20_pct, max_loss_20_pct, loss_next_20_pct,
    forward_return_30_pct, max_gain_30_pct, gain_next_30_pct, max_loss_30_pct, loss_next_30_pct,
    forward_return_40_pct, max_gain_40_pct, gain_next_40_pct, max_loss_40_pct, loss_next_40_pct
  FROM `your-project.features.daily_future_features`
),
unpivoted AS (
  SELECT
    pattern, rate
  FROM balance
  UNPIVOT(rate FOR pattern IN (
    forward_return_10_pct, max_gain_10_pct, gain_next_10_pct, max_loss_10_pct, loss_next_10_pct,
    forward_return_20_pct, max_gain_20_pct, gain_next_20_pct, max_loss_20_pct, loss_next_20_pct,
    forward_return_30_pct, max_gain_30_pct, gain_next_30_pct, max_loss_30_pct, loss_next_30_pct,
    forward_return_40_pct, max_gain_40_pct, gain_next_40_pct, max_loss_40_pct, loss_next_40_pct
  ))
)
SELECT
  pattern,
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
GROUP BY pattern
ORDER BY pattern
```
