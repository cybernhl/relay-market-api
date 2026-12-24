# 後端架構規劃

- 狀態機：LISTED→PRESENTED→PAID_ESCROW→MATCH_SENT→ACKED→HANDSHAKING→MATCH_COMPLETED→SESSION_ACTIVE→SETTLING→CLOSED，分支 DISPUTED/REFUNDED/EXPIRED
- 限時未完成交握自動作廢，退款入買方帳戶餘額
- 重送：新 attempt 配發新入口參數，冷卻與次數上限
- 收據對帳後放款，爭議凍結

狀態：PoC 已實作對應機制並拆分進 repo（v0.1.0-poc）；正式版依驗證結果逐步落實。

## Server 群組證書與 epoch 仲裁（SPEC §19）

- 成員加入：賣家帳號授權 + 商城審核/試連後核發簽章證書（seller/server/公鑰/角色/優先序/效期/group_id）。
- 成員移除：撤銷證書 + 輪替群組金鑰，新金鑰 sealed 下發其餘成員（被移除者拿不到）。
- 故障仲裁：presence/LWT + 低頻心跳閾值確認後核發單調 epoch/lease 給次順位 server；SDK 端以 epoch fencing 拒絕舊 epoch 與同 epoch 衝突。
