# ヒストグラム用の bucket テーブルを作成する

`daily_future_features` を UNPIVOT して、損益率の種類（`pattern`）ごとに 1% 刻みで件数を集計します。このCSVをローカルに渡してヒストグラムを描画します。

`daily_future_features` はシグナル不問（＝ランダムエントリー）の将来損益なので、大陽線版と異なりシグナルフラグとのJOINは不要です。テーブルを直接 UNPIVOT して集計するだけで済みます。

```googlesql
-- ============================================================================
-- ランダムエントリーの損益率分布（ヒストグラム用 bucket 集計）
--
-- daily_future_features は「翌営業日エントリーの場合の将来損益」を
-- シグナル不問（＝ランダムエントリー）で計算済みのテーブルなので、
-- daiyousen版と異なりシグナルフラグとのJOINは不要。
-- daily_future_features を直接UNPIVOTして集計するだけでよい。
--
-- 出力列は config.py の RANDOM.col_pattern（'pattern'）に合わせている。
-- ============================================================================
WITH balance AS (
  SELECT
    forward_return_10_pct, max_gain_10_pct, gain_next_10_pct, max_loss_10_pct, loss_next_10_pct,
    forward_return_20_pct, max_gain_20_pct, gain_next_20_pct, max_loss_20_pct, loss_next_20_pct,
    forward_return_30_pct, max_gain_30_pct, gain_next_30_pct, max_loss_30_pct, loss_next_30_pct,
    forward_return_40_pct, max_gain_40_pct, gain_next_40_pct, max_loss_40_pct, loss_next_40_pct
  FROM `your-project.features.daily_future_features`
),
unpivoted AS (
  SELECT
    pattern,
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
  pattern,
  ROUND(rate, 0) AS bucket_rate,
  COUNT(*)       AS count
FROM unpivoted
GROUP BY pattern, bucket_rate
ORDER BY pattern, bucket_rate
```
