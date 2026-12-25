# 初代全測報告（2026-12-25）

## 全流程實測（兩網站 + 本地雙 SDK 實例）

Pages 買方 / EdgeOne 賣方、gateway 對公開 init 發媒合、本地兩個
SDK 實例收 init 通知跑後續，逐步證據（訂單 ord-my2zl7jczmtgqg）：

```
[site] Pages buyer HTTP 200 / EdgeOne seller HTTP 200
[init] both SDK instances subscribed wait topics
[order] HTTP 201 step=媒合通知已發送，等待雙手機 SDK ack
[dispatch] client/server role, init+real topics
[handshake] hello:client / hello:server on broker real topic
[report] handshaked x2 -> active
[txn] prepared KV weird headers preserved
[txn] server double-decrypted processing body, client never saw plaintext
[txn] client extracted decrypted processed response PASS
[report] completed x2 -> closed, 已結算賣家 90% / 平台 10%
[settle] buyer balance=900 escrow=0
GEN1 FULL FLOW PASS
```

## 全部既有測試（同日彙總，0 失敗）

| 項目 | 結果 |
|---|---|
| PoC run_all | 300 passed / 0 failed（unit 148、server_group 51、e2e 23、marketplace 78） |
| 怪異 HTTP | 390/390 PASS（accept 335 / reject 55） |
| 怪異 response chain 雙層加密 | 538/538 PASS（accept 489 / reject 49） |
| plugin npm test | 27 passed |
| workers node test | 6 pass（含配對/dispatch 全流程） |
| gateway smoke + config | ok |
| demo server/client smoke | ok |
| 線上雙部署購買 Pages/EdgeOne | 雙邊 closed、餘額 1000→900 |
| full-external（公開 init + EMQX Cloud real） | 13/13 PASS |

## 全車可實測狀態

- 電腦雙無痕 + 兩支手機：可實測（手冊 gen1-full-flow-test.md）。
  手機 APK 由 Actions android-demo artifact 提供，KVM 模擬器
  驗證 autostart 怪異測試；真機收 init 通知待 Sit 實測回報。
- 簡化版標明：公開 EMQX init+real、媒合訊息未 sealed/簽章、
  demo 共享密語；正式版 gateway 常駐 + sealed + 客戶 broker。
