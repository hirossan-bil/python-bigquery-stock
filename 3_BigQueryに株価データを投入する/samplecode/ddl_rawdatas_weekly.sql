CREATE TABLE IF NOT EXISTS `your-gcp-project-id.rawdatas.weekly`
(
  ticker      STRING  OPTIONS(description="銘柄コード（例: 1301）"),
  weekly_key  INT64   OPTIONS(description="週を特定するキー。その週の月曜日のyyyymmdd整数。daily.weekly_keyとJOINするキー。"),
  open        FLOAT64 OPTIONS(description="週始値（その週の最初の営業日の始値）"),
  high        FLOAT64 OPTIONS(description="週高値（その週の最高値）"),
  low         FLOAT64 OPTIONS(description="週安値（その週の最安値）"),
  close       FLOAT64 OPTIONS(description="週終値（その週の最後の営業日の終値）"),
  volume      INT64   OPTIONS(description="週出来高（その週の出来高合計）"),
  market      STRING  OPTIONS(description="市場区分（東P / 東S / 東G）")
)
CLUSTER BY ticker
OPTIONS(description="週足rawdata。yfinanceから取得。weekly_keyはdaily.weekly_keyとJOINするキー（前週データを参照）。");
