# 第一代驗證平台評估與完整流程測試規劃

日期：2026-12-25（EdgeOne Makers 評估補入同日）
狀態：評估報告（Google 文件已可讀，內容為騰訊雲 EdgeOne Makers 教學，評估見 §1）

## 1. EdgeOne Makers 評估（Google 文件內容）

文件介紹騰訊雲 EdgeOne Makers：serverless 全端託管，靜態站、
Edge Functions + Cloud Functions、KV 1GB、Blob 1GB、PostgreSQL（Beta）免費；
無 SSH、無常駐程序，Cloud Functions 單次上限 120 秒；
免費版非商用、無 SLA；國際站免備案。

### 1.1 對照 relay 第一代驗證平台

| 元件 | EdgeOne 能否承載 | 評估 |
|---|---|---|
| plugin 靜態 demo | ✅ 靜態站 | 可作 Pages 的備援/對照部署（第二個 URL 驗證 plugin 框架無關、宿主嵌入不綁 Cloudflare）；主部署維持 Cloudflare Pages（已上線驗證） |
| market-api | ⚠️ Edge/Cloud Functions | 可做備援/對照實作（同一 API 契約第二實作，驗證契約不綁 Workers）；120 秒上限對 HTTP API 足夠，但媒合狀態推進/逾時掃描需外部排程觸發，不如 Workers 現行做法順；主線維持 Workers+D1 |
| init-gateway | ❌ 無常駐 | gateway 要長駐訂閱 init broker、收 ack/completed/tamper 事件；serverless 無 SSH/常駐，函式最長 120 秒，無法承載。第一代維持公開 init + 本機/PoC gateway，正式版 VPS |
| broker real | ❌ | 無 MQTT broker 託管、無長連線 topic ACL；broker real 維持客戶自備（AWS IoT 優先）/ EMQX Cloud 驗證 |
| 資料庫 | ⚠️ PostgreSQL Beta 免費 | 見 §3.1 PG vs D1/SQLite；Beta + 免費額度不確定，不作權威帳本 |
| KV 1GB | ⚠️ | 可放 demo 設定/種子快照/媒合指標彙總；不可放密鑰、不可作 escrow 帳本（無交易一致性保證） |
| Blob 1GB | ⚠️ | 可放動畫 GIF/MP4、測試向量、驗證報告產物；注意公開可讀假設，不放敏感檔 |

### 1.2 區域延遲與資料落地風險

- EdgeOne 節點以中國/新加坡為主：台灣使用者連新加坡延遲可接受，
  但若流量經中國節點，延遲與跨境傳輸不確定性上升。
- 資料落地：帳本/訂單若放騰訊雲 PG/KV，資料在中國/新加坡法域，
  與「匿名撮合、平台不看內容」的定位衝突（即使內容 E2E 加密，
  metadata 落地仍是信任問題）；第一代驗證只放假名 demo 資料可接受，
  正式版不放真實帳本/個資。
- 免費非商用 + 無 SLA + 額度縮水風險：免費方案條款可隨時調整
  （前例：HiveMQ Serverless 2026-12-31 退場），只能當備援/對照，
  不能當唯一部署；所有資料須可匯出、部署可重現（靜態檔+SQL 在 git）。

### 1.3 採用建議

- **採用（備援/對照）**：plugin 靜態 demo 第二部署點；
  market-api API 契約對照實作（可選，12/28 後）；
  Blob 放公開驗證產物。
- **不採用**：gateway/broker 常駐、權威帳本（PG Beta）、
  任何真實密鑰/個資存放、正式營運主部署。
- 理由：EdgeOne 補的是「第二個 serverless 託管點」，
  不是 relay 缺的長駐信令與 broker；主線 Cloudflare 已驗證，
  換主線成本高於收益，備援價值在於證明 plugin/API 契約可攜。

### 1.4 驗證步驟（若 Sit 開帳號）

1. 註冊國際站（免備案），確認免費額度現行條款與區域選項（優先新加坡）。
2. 部署 plugin 靜態 demo（同 Pages staging 內容），驗證 /demo/ api 模式
   跨域呼叫 Workers 後端 CORS 需加 EdgeOne 網域。
3. 量測台灣→EdgeOne 靜態載入延遲，與 Pages 對照記錄。
4. （可選）Cloud Functions 實作 health/listings 唯讀端點對照契約。
5. 確認 KV/Blob/PG 免費額度、匯出方式、刪除帳號資料清除政策後，
   才放任何 demo 資料；真實密碼/密鑰永不放入。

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
| EdgeOne PostgreSQL（Beta 免費） | 備援/對照 | 見 §3.1；不作權威帳本 |

### 3.1 PostgreSQL（EdgeOne Beta）vs D1/SQLite

- 功能：PG 交易/並發/型別強於 SQLite，正式版帳本若量大是候選；
  但第一代資料量小，SQLite 已足夠，PG 優勢用不到。
- 一致性與可攜：D1/SQLite/Room3 同 SQL 方言、同一份 schema 產生，
  本機可重播；換 PG 等於第二套 schema 與遷移，驗證期不值得。
- 風險：EdgeOne PG 為 Beta + 免費，額度/存續/備份政策不確定，
  資料落地中國/新加坡（§1.2）；權威 escrow 帳本不放 Beta 免費庫。
- 結論：第一代維持 D1 主庫 + Room3 本地；PG 只在 EdgeOne 對照實作
  需要時放假名 demo 資料，正式版再依量評估自架/託管 PG。

關係定版：
- 後端權威帳本 = D1（Workers），不搬到 Room、不搬到 EdgeOne PG Beta。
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
- EdgeOne 備援部署（§1.4）為可選項，不擋主線；Sit 開帳號後再執行。

### 4.3 通過標準

- 端到端主流程 + 異常路徑全綠，ledger 守恆，client blindness 成立，
  無真實密碼出現在程式碼/DB/repo/log，指標有數字可回報。


## 雙部署點串接狀態（2026-12-25）

- EdgeOne 備援站已部署：https://relay-market-demo-dpfcqmbeg8ez.edgeone.dev/
  與 Cloudflare Pages 主站 https://relay-market-demo.pages.dev/ 互鏈，
  兩邊 api 模式共用本 Workers + D1 後端。
- CORS 已放行 EdgeOne 網域（exact + 專案前綴 pattern），雙邊購買流程驗證通過
  （開戶 1000 → 購買 → 結算 → 餘額 900）。
