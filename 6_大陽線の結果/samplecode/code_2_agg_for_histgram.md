# code_2: 大陽線シグナルの損益率分布（ヒストグラム用 bucket 集計）

`great_bullish_flags` を UNPIVOT し、損益率を1%刻みのバケットに丸めて件数を数えます（ヒストグラム描画用の元データ）。

ランダム版（記事5）と異なるのは、パターン列に加えて `R, X, great_bullish_flag` でも `GROUP BY` する点です。`great_bullish_flag` は 0/1 の両方を残しておき、絞り込みは描画側（`plot_utils` の `filters`）で行います。

出力列は `config.py` の `GREATBULLISH.col_pattern`（`'rate_pattern'`）に合わせています。

> ⚠️ プロジェクトID等は `your-project` にマスクしています。

```sql
-- ============================================================================
-- 大陽線シグナルの損益率分布（ヒストグラム用 bucket 集計）
--
-- great_bullish_flags は daily_future_features に大陽線判定(R×X 全24パターン)
-- を付与したテーブル。ランダム版と異なり、パターン列に加えて
-- R, X, great_bullish_flag でも GROUP BY する。great_bullish_flag は 0/1 の
-- 両方を残しておき、絞り込みは描画側（plot_utils の filters）で行う。
--
-- 出力列は config.py の GREATBULLISH.col_pattern（'rate_pattern'）に合わせている。
-- ============================================================================
WITH balance AS (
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
  ROUND(rate, 0) AS bucket_rate,
  COUNT(*)       AS count
FROM unpivoted
GROUP BY rate_pattern, R, X, great_bullish_flag, bucket_rate
ORDER BY rate_pattern, R, X, great_bullish_flag, bucket_rate
```
