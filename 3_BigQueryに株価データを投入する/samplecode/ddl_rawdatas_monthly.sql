CREATE TABLE IF NOT EXISTS `your-gcp-project-id.rawdatas.monthly`
(
  ticker       STRING  OPTIONS(description="銘柄コード（例: 1301）"),
  monthly_key  INT64   OPTIONS(description="月を特定するキー。その月のyyyymm整数。daily.monthly_keyとJOINするキー。"),
  open         FLOAT64 OPTIONS(description="月始値（その月の最初の営業日の始値）"),
  high         FLOAT64 OPTIONS(description="月高値（その月の最高値）"),
  low          FLOAT64 OPTIONS(description="月安値（その月の最安値）"),
  close        FLOAT64 OPTIONS(description="月終値（その月の最後の営業日の終値）"),
  volume       INT64   OPTIONS(description="月出来高（その月の出来高合計）"),
  market       STRING  OPTIONS(description="市場区分（東P / 東S / 東G）")
)
CLUSTER BY ticker
OPTIONS(description="月足rawdata。yfinanceから取得。monthly_keyはdaily.monthly_keyとJOINするキー（前月データを参照）。");
