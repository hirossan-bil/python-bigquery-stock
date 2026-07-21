CREATE TABLE IF NOT EXISTS `your-gcp-project-id.rawdatas.daily`
(
  ticker        STRING  OPTIONS(description="銘柄コード（例: 1301）"),
  trading_date  DATE    OPTIONS(description="取引日"),
  open          FLOAT64 OPTIONS(description="始値"),
  high          FLOAT64 OPTIONS(description="高値"),
  low           FLOAT64 OPTIONS(description="安値"),
  close         FLOAT64 OPTIONS(description="終値"),
  volume        INT64   OPTIONS(description="出来高"),
  weekly_key    INT64   OPTIONS(description="前週を特定するキー。その日が属する週の前週月曜日のyyyymmdd整数。週足テーブルとのJOINキー。"),
  monthly_key   INT64   OPTIONS(description="前月を特定するキー。その日が属する月の前月のyyyymm整数。月足テーブルとのJOINキー。"),
  market        STRING  OPTIONS(description="市場区分（東P / 東S / 東G）")
)
PARTITION BY trading_date
CLUSTER BY ticker
OPTIONS(description="日足rawdata。yfinanceから取得したOHLCV。fullgrid（欠損日NULL補完）・休止廃止銘柄除外済み。");
