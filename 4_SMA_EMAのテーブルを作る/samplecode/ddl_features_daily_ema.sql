CREATE TABLE IF NOT EXISTS `your-gcp-project-id.features.daily_ema`
(
  ticker             STRING  OPTIONS(description="銘柄コード（例: 1301）"),
  trading_date       DATE    OPTIONS(description="取引日"),
  ema_5              FLOAT64 OPTIONS(description="5日指数平滑移動平均"),
  ema_5_pct          FLOAT64 OPTIONS(description="ema_5 ÷ close（株価水準に依存しない比率）"),
  ema_10             FLOAT64 OPTIONS(description="10日指数平滑移動平均"),
  ema_10_pct         FLOAT64 OPTIONS(description="ema_10 ÷ close"),
  ema_20             FLOAT64 OPTIONS(description="20日指数平滑移動平均"),
  ema_20_pct         FLOAT64 OPTIONS(description="ema_20 ÷ close"),
  ema_30             FLOAT64 OPTIONS(description="30日指数平滑移動平均"),
  ema_30_pct         FLOAT64 OPTIONS(description="ema_30 ÷ close"),
  ema_40             FLOAT64 OPTIONS(description="40日指数平滑移動平均"),
  ema_40_pct         FLOAT64 OPTIONS(description="ema_40 ÷ close"),
  ema_50             FLOAT64 OPTIONS(description="50日指数平滑移動平均"),
  ema_50_pct         FLOAT64 OPTIONS(description="ema_50 ÷ close"),
  ema_60             FLOAT64 OPTIONS(description="60日指数平滑移動平均"),
  ema_60_pct         FLOAT64 OPTIONS(description="ema_60 ÷ close"),
  used_in_exam_ema   INT64   OPTIONS(description="検証対象として使用可能かのフラグ（1=使用可）。ema_60まで算出済みかどうかで判定。"),
  sec_id             INT64   OPTIONS(description="closeが連続する区間を識別するID（ticker単位で採番）。"),
  len_sec_id         INT64   OPTIONS(description="sec_idが示す区間の長さ（本数）。")
)
PARTITION BY trading_date
CLUSTER BY ticker
OPTIONS(description="EMA（指数平滑移動平均）特徴量テーブル。closeが連続する区間内で、先頭span本のSMAをシードに再帰計算。全件洗い替え（TRUNCATE&INSERT）で更新。");
