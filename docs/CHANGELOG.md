## 2026-12-29 再次全測試（retest）

- 全套件：PoC run_all 300/300（unit 148 + server_group 51 + e2e 23 + marketplace 78）、怪異 HTTP 480/480、雙層加密 chain 605/605、robustness fuzz 316 probes 0 failures、plugin npm 27 passed、Workers node --test 6/6；各 repo smoke ok（demo-client public-surface 紅燈已修並複驗）
- 同一 session 連續 30 筆 txn（混怪異 payload）：30/30 成功，延遲 median 203ms / p95 291ms / max 303ms；結算 settled=30、charge=400、refund=50、disputed=[]
- 線上全過程：賣家上架 201 → 買家購買 201 託管 → init dispatch 雙實例收到 → ack → real 交握（Ed25519+X25519）→ 怪異 KV 雙層加密 txn → 雙 completed → closed 結算 90/10（買家 900/0、賣家 1090）；Pages/Workers/EdgeOne HTTP 200、CORS preflight 204
- 發現：公開 init broker 匿名傳遞不穩定（MQTT5 不傳遞、3.1.1 偶遺失，dispatch 4 次有效嘗試 2 次未送達）；EdgeOne 備援仍舊 zip（6698 vs Pages 7372 bytes）；線上 listings 含 retest 資料待清理。報告 docs/retest-2026-12-29.md

## 2026-12-29 public 前整理

- README 補結構圖（core/shared/app 分層對照）、模組職責表、快速開始、文件索引；LICENSE proprietary 佔位提醒（授權待 owner 決定）
- secret 掃描（工作樹 + git history）：無真實密碼/token/私鑰，命中皆範例/測試佔位值
- transport 洩漏檢查：公開面（README/plugin/demo）維持中性用語；技術文件與程式碼內部實作細節屬內部文件，public 前由 owner 決定揭露範圍

## 2026-12-28 多輪長時間測試第二天結案（issue #13）

- 第二天全程（2026-12-27 01:36 – 2026-12-28 02:11 Asia/Taipei）113/113 suite-runs PASS，0 失敗：怪異 HTTP 390×29、雙層加密 chain 538×29、robustness fuzz 316×29、全流程 300×26，合計 43,876 案例執行；全流程平均 90.4s、最長 91.6s
- 排程段 103 筆全過（含 2026-12-27 12:10 一組額外怪異+fuzz 三件套，照實計入）；兩天合計 312/312 suite-runs PASS、122,496 案例執行
- 彙總 docs/long-run-test-report.md 第二天結案章節；加密 outbox 回覆 issue #13 新序號；cron relay-long-run-test-day2 移除
- 未涵蓋不變：真機手機收 init、Kotlin CI、公開 broker 長時間穩定性

## 2026-12-27 多輪長時間測試第二天啟動（issue #13）

- 奇特/怪異 request & respond（拆 KV 自動打、雙層加密、複雜狀況）；首批 3 輪 10/10 suite-runs PASS（4,032 案例執行，0 失敗）
- cron relay-long-run-test-day2 每小時一輪（怪異390+雙層鏈538+fuzz316+全流程300）至 2026-12-28 01:38 Asia/Taipei 到期彙總+加密 outbox 回覆 issue #13 新序號+移除排程
- 報告 docs/long-run-test-report.md 第二天章節

## 2026-12-27 多輪長時間測試結案（issue #13）

- 全程（2026-12-25 22:40 – 2026-12-26 22:11 Asia/Taipei）199/199 suite-runs PASS，0 失敗：怪異 HTTP 390×55、雙層加密 chain 538×55、robustness fuzz 316×55、全流程 300×34，合計 78,620 案例執行
- 排程段 99 筆全過（含 2026-12-26 09:10 一組額外怪異+fuzz 三件套，照實計入）；全流程平均 90.9s、最長 102.3s
- 彙總 docs/long-run-test-report.md；加密 outbox 回覆 issue #13；cron relay-long-run-test 移除
- 未涵蓋不變：真機手機收 init、Kotlin CI、公開 broker 長時間穩定性

## 2026-12-25 多輪長時間測試（issue #13）

- scripts/long_run_test.py：每輪怪異390+雙層鏈538+fuzz316、每3輪全流程300，失敗分類記錄不吞錯
- 首批 30 輪 100/100 suite-runs PASS（40,320 案例執行，0 失敗）；cron relay-long-run-test 每小時一輪至 2026-12-26 22:38 自動彙總+outbox 回覆+移除排程
- 報告 docs/long-run-test-report.md

## 2026-12-25 初代全流程橋接

- Workers：pairings 表 + dispatch（MQTT over WSS 發媒合通知到 relay/gen1/wait/{identity}）、配對碼 claim 輔助、手機 report handshaked/completed 雙完成結算、30 分鐘逾時作廢退款、賣家訂單端點；node test 6/6，線上雙 SDK 實例全流程 PASS
- 手冊 docs/gen1-full-flow-test.md、全測報告 docs/gen1-full-test-report.md（既有測試全彙總 0 失敗）

# relay-market-api CHANGELOG

## v0.3.0-plan（2026-12-24）

- 2026-12-25：初代驗證公開 Demo 雙部署點串接：Workers CORS `ALLOWED_ORIGINS` 加入 EdgeOne 網域（exact + `https://relay-market-demo-*.edgeone.dev` pattern，cors.js 萬用字元只比對一段 [a-z0-9-]，其他 edgeone 子網域仍 403）；Workers 已部署，node test 5/5（含 EdgeOne preflight 204/惡意 403）；線上雙 origin 驗證：preflight 204、開戶 1000→購買 svc-tw-01→結算 closed→餘額 900（Pages 與 EdgeOne 各一遍）

- 第一代驗證平台評估 docs/gen1-validation-platform.md（2026-12-25）：SQLite/Room3/D1 分工、完整流程測試規劃
- EdgeOne Makers 評估（2026-12-25，Google 文件已讀）：騰訊雲 serverless 全端託管（靜態/Edge+Cloud Functions/KV 1GB/Blob 1GB/PG Beta 免費、無常駐、函式 120s、免費非商用無 SLA、國際站免備案）；採用為 plugin 靜態備援與 API 契約對照，不採用於 gateway/broker 常駐與權威帳本，中國/新加坡區域延遲、資料落地與免費額度縮水風險明列，附驗證步驟

- 完整流程缺失審查 docs/flow-gap-audit.md：媒合前/中/後、雙層加密加工 key、Ktor executor、錯誤/結算/風控/觀測/版本/合規，分級 P0(12/28前)/P1(上線前)/P2
- PRODUCTION-PLAN v0.3 §8 彙總 P0 清單與現況更新

## v0.2.0-demo（2026-12-24）

- 切換 D1：建立 `relay-market-demo`、套用 schema.sql（accounts/listings/orders/escrow_ledger + 種子）、wrangler binding `DB` 部署；移除 Durable Object demo store（migration v2 deleted_classes），health `store:"d1"`
- 補 plugin api 模式端點：listings validate-config/test-connection（後端複檢、密碼遮罩、不存密鑰；demo 試連，正式版 gateway 實際試連）、orders refund（逾時立即退款）
- 驗證：node test 5/5；線上 curl 全流程（開戶 1000、TW 結算後 900、SG 逾時→重送 attempt 2→結算、最終餘額 780/託管 0）

- 2026-12-24：Git 工作規則 docs/git-workflow.md（動手前 fetch/pull --rebase 同步、不開分支、禁止 force push）

- Workers 後端 demo：workers/ 模組化（routes/services/repositories 分離、單一職責），API 上架/下單/訂單狀態/重送/餘額、CORS 限宿主、mock 媒合狀態推進（逾時重送/自動退款、結算 90/10、escrow ledger）
- 部署 relay-market-api-demo.sitdev002.workers.dev，curl 全流程驗證通過；本機 node test 4/4
- D1 schema（accounts/listings/orders/escrow_ledger）與 repository SQL 已備；部署 token 缺 D1 Edit（wrangler d1 Authentication error），暫用 Durable Object 單例持久化，補權限後依 wrangler.toml 切 D1

## v0.1.0-poc（2026-12-24）

- 2026-12-24：PRODUCTION-PLAN 主副本入 git（docs/PRODUCTION-PLAN.md）；慣例：plan 每次更動 commit+push、同步 History/CHANGELOG，其餘 repo 只連結不複製

- 2026-12-24：README History 章節 + docs/CHANGELOG.md；修正狀態敘述與文件索引
- 2026-12-24：SPEC §19 server 群組：成員證書核發、移除撤銷+群組金鑰輪替、epoch/lease 仲裁（`d337ecc`）
- 2026-12-24：補齊 .gitignore、LICENSE 佔位、SECURITY.md、CI workflow、版本 badge（`0c1eb25`）
- 2026-12-24：PoC 拆分進 repo：marketplace/platform/platform_api（託管上架、escrow/餘額、媒合狀態機、結算、風控），vendored 模組見 VENDORED.md（`db5f7cc`）
- 2026-12-24：初始骨架：README + docs/architecture.md（`e364d2b`）

> 本 repo 全程 private；授權方式待定（見 LICENSE 佔位）。
