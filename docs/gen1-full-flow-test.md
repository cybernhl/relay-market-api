# 初代全流程實測手冊（一台電腦 + 兩支手機）

設計（Sit 定版）：兩支手機 SDK 內建 init broker、已在 init 上等待；
商城點購買後，商城/Init Gateway 直接往 init 發媒合通知，雙手機 SDK
收到後自動 ack / 交握 broker real / 跑怪異 demo / 回報商城結算。
配對碼為輔助入口（通知漏收時手動領取），UI 保留。

簡化版標明（初代驗證）：init 與 broker real 皆公開 EMQX
（`broker.emqx.io:8883` TLS，不同 topic 命名空間），不下發任何
Cloud 憑證；媒合訊息未 sealed/簽章。正式版改 gateway 常駐 dispatch
+ sealed 媒合 + 客戶 broker real（SPEC §18.6）。

## 準備

1. 兩支手機安裝 Android demo APK：GitHub Actions `android-demo`
   workflow 的 artifact `android-demo-result` 內含 `app-debug.apk`
   （relay-demo-client-app repo，需登入 GitHub 下載），或 Android
   Studio 開 `android/` 直接 Run。
2. 電腦開兩個無痕視窗：
   - 買方：https://relay-market-demo.pages.dev/demo/?as=buyer
     （身分 `demo-buyer-1`）
   - 賣方：https://relay-market-demo-dpe1xswbxoxo.edgeone.dev/demo/?as=seller
     （身分 `seller-8f2`，種子商品「台灣節點加工服務」賣家）
   也可兩邊都用 Pages/EdgeOne 任一站，`?as=` 決定身分。

## 步驟

1. 手機 A（買方）：開 app → 按「買方 client」→ 身分確認
   `demo-buyer-1` → 按「開始等待媒合（SDK 內建 init）」。
2. 手機 B（賣方）：開 app → 按「賣方 server」→ 身分 `seller-8f2`
   → 按「開始等待媒合」。
3. 電腦買方視窗：上架列表點「台灣節點加工服務」→ 購買 NT$100。
   後端付款託管後 gateway dispatch 媒合通知到 init 等待 topic。
4. 雙手機自動：收到媒合 → ack → broker real hello 交握 → 回報
   handshaked → 跑怪異 request/response 雙層加密 demo 55 筆 →
   回報 completed。UI 即時顯示每步。
5. 電腦買方「我的訂單」與賣方「賣家訂單」看狀態：雙手機
   completed 後訂單 closed、已結算賣家 90% / 平台 10%，買方
   餘額 1000→900。
6. 輔助入口：若手機沒收到通知，訂單列有輔助配對碼，手機輸入
   後按「領取」走同一後續流程。
7. 逾時：30 分鐘雙手機未完成，訂單作廢退款回買方餘額。

## 已實測證據（2026-12-25，本地雙 SDK 實例代替手機）

兩網站（Pages 買方/EdgeOne 賣方）+ 本地兩個 SDK 實例訂閱 init
等待 topic → 購買 dispatch → ack → hello 交握 → 怪異 KV 雙層加密
txn → completed 回報 → 結算 closed、餘額 900。逐步證據見
[gen1-full-test-report.md](gen1-full-test-report.md)。
