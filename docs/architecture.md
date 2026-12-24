# 後端架構規劃

- 狀態機：LISTED→PRESENTED→PAID_ESCROW→MATCH_SENT→ACKED→HANDSHAKING→MATCH_COMPLETED→SESSION_ACTIVE→SETTLING→CLOSED，分支 DISPUTED/REFUNDED/EXPIRED
- 限時未完成交握自動作廢，退款入買方帳戶餘額
- 重送：新 attempt 配發新入口參數，冷卻與次數上限
- 收據對帳後放款，爭議凍結

狀態：規劃中，依 PoC 驗證結果逐步落實。
