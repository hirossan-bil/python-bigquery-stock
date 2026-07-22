CREATE TABLE IF NOT EXISTS `your-gcp-project-id.features.daily_sma`
(
  ticker             STRING  OPTIONS(description="銘柄コード（例: 1301）"),
  trading_date       DATE    OPTIONS(description="取引日"),
  sma_5              FLOAT64 OPTIONS(description="5日単純移動平均"),
  sma_10             FLOAT64 OPTIONS(description="10日単純移動平均"),
  sma_20             FLOAT64 OPTIONS(description="20日単純移動平均"),
  sma_30             FLOAT64 OPTIONS(description="30日単純移動平均"),
  sma_40             FLOAT64 OPTIONS(description="40日単純移動平均"),
  sma_50             FLOAT64 OPTIONS(description="50日単純移動平均"),
  sma_60             FLOAT64 OPTIONS(description="60日単純移動平均"),
  used_in_exam_sma   INT64   OPTIONS(description="検証対象として使用可能かのフラグ（1=使用可）。sma_60まで算出済みかどうかで判定。"),
  sec_id             INT64   OPTIONS(description="closeが連続する区間を識別するID（ticker単位で採番）。"),
  len_sec_id         INT64   OPTIONS(description="sec_idが示す区間の長さ（本数）。")
)
PARTITION BY trading_date
CLUSTER BY ticker
OPTIONS(description="SMA（単純移動平均）特徴量テーブル。rawdatas.dailyのcloseが連続する区間ごとに計算。全件洗い替え（TRUNCATE&INSERT）で更新。");
