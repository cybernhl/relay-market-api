# 第一代驗證平台評估與完整流程測試規劃

日期：2026-12-25
狀態：評估報告（Google 文件內容未成功讀取，見 §1 限制）

## 1. Google 文件讀取限制（誠實標示）

Sit 提供的文件連結以公開抓取開啟只得到 Google Docs loading / File could not open；
Google Docs connector 目前未連接（not_connected），無法以帳號權限讀取內文。
因此本報告**未評估該文件內具體服務內容**，不臆測其服務清單。
待 Sit 連接 Google Docs、或把文件匯出 md/txt/pdf 上傳、或開「知道連結的人可檢視」後，
再逐項對照 §2 的評估框架補上結論。

評估框架（文件到位後逐項打分）：

| 面向 | 問題 |
|---|---|
| 媒合信令 | 能否取代/備援第一代公開 init broker？有無 ACL、保留訊息、QoS、SLA？ |
| 資料面 | 能否承載 broker real 角色（長連線、topic 隔離、動態憑證/撤銷）？ |
| 後端託管 | 能否跑 market-api / init-gateway 長駐程序？免費額度與睡眠政策？ |
| 資料庫 | 是否提供 SQLite 相容或可匯出 SQL？備份/還原？ |
| 成本/資格 | 註冊要手機/信用卡嗎？免費額度、商業用途限制、地區限制？ |
| 風險 | 服務終止前例、資料可攜性、供應商鎖定、條款是否允許轉售/媒合用途？ |

## 2. 第一代驗證平台定位

目標不是正式營運，而是用最低成本驗證完整鏈路：
宿主 plugin → market-api（Workers+D1）→ init-gateway（公開 init 第一代）
→ SDK server/client（KMP+Ktor）→ broker real（EMQX Cloud）→ mock target
雙層加密 response → 結算/退款。

已就緒：plugin demo（Pages）、Workers+D1 後端、公開 init 定版、EMQX broker real、
390+538 筆怪異傳輸測試、Spring Boot starter、KMP 骨架。
缺口：KMP CI 轉綠產 jar/AAR、真 SDK 端到端（非 PoC 模組）串全鏈、媒合指標記錄。

## 3. 資料庫評估：SQLite / Room3 / D1

資料量小（帳戶/上架/訂單/escrow ledger，demo 級），SQLite 完全足夠。

| 選項 | 適用位置 | 評估 |
|---|---|---|
| Cloudflare D1（現行） | market-api 後端 | 本質是託管 SQLite；Free：500MB/庫、5GB/帳號、讀 500 萬列/日、寫 10 萬列/日、單庫單執行緒排隊。已上線驗證，維持為後端主庫 |
| 本地 SQLite 檔 | gateway / 本機驗證 / Spring Boot demo | 零依賴、可攜、SQL 與 D1 相容；適合離線流程測試與種子資料重播 |
| Jetpack Room3 + SQLite（KMP） | SDK client/server 本地持久化 | Room 3（androidx.room3）KMP 支援 Android/iOS/JVM，BundledSQLiteDriver 統一 SQLite 版本，coroutines-first、KSP-only。適合 SDK 存 session/KV/收據/離線佇列；注意無 iosX64、每 target 需 KSP 設定、Web 需自備 worker |
| SQLDelight | KMP 替代 | 若 Room3 CI 整合卡關的備案；不要與 Room 並存 |

關係定版：
- 後端權威帳本 = D1（Workers），不搬到 Room。
- SDK 本地狀態 = Room3/SQLite（KMP 共用 schema 概念，SQL 方言與 D1 對齊）。
- 驗證平台本機重播 = SQLite 檔，schema 由同一份 SQL 產生，避免三套漂移。
- 密鑰/密碼永不入 DB 種子、程式碼、repo、文件；種子只放假名帳號與示範商品，
  憑證走環境變數/secret store，DB 只存 hash/遮罩後欄位。

## 4. 完整流程測試規劃

### 4.1 層級

1. 單元/向量：既有 390 怪異 request + 538 雙層加密 response，Kotlin 向量 CI 對照。
2. 元件：plugin mock/api 雙模式、Workers API curl 全流程、gateway 健康檢查、
   Ktor executor MockEngine、Spring Boot starter context test。
3. 端到端（第一代驗證主菜）：
   賣家上架（表單/貼上/匯入→格式檢查→試連）→ 買家付款 escrow →
   init topic1 sealed match → 雙方 ack → broker real 交握 → 完成回報 →
   離開 init → 兩階段加工多筆 txn（含雙層加密 response）→ 收據對帳 → 結算 90/10。
4. 異常路徑：賣家離線逾時退款、重送（60s 冷卻/3 次上限）、交握失敗、
   單方未回報、解密失敗零容忍中止+strike、備援 init 切換、server 群組 failover。
5. 資料庫驗證：每階段查 D1（訂單狀態機、escrow ledger 平衡、餘額守恆），
   SDK 本地 Room/SQLite 查 session/KV/收據與後端一致；重跑種子可重置。
6. 指標：媒合成功率、逾時率、下單→SESSION_ACTIVE 時長、txn RTT，寫入驗證報告。

### 4.2 執行順序（12/28 前）

- 先 KMP CI 轉綠（JVM jar 為門檻），再真 SDK 串 EMQX+公開 init 全鏈一遍。
- D1 種子/重置腳本與 ledger 守恆檢查自動化。
- Room3 本地持久化先盲寫 schema/DAO，CI 編譯驗證，不本機跑 gradle。
- Google 文件服務到位後，依 §1 框架評估是否替換任一第一代元件。

### 4.3 通過標準

- 端到端主流程 + 異常路徑全綠，ledger 守恆，client blindness 成立，
  無真實密碼出現在程式碼/DB/repo/log，指標有數字可回報。
