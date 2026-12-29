# relay-market-api

[![CI](https://github.com/cybernhl/relay-market-api/actions/workflows/ci.yml/badge.svg)](https://github.com/cybernhl/relay-market-api/actions/workflows/ci.yml)

Version: `v0.1.0-poc`（PoC 階段，介面可能變更）

Marketplace backend — accounts, escrow ledger, matching state machine, dynamic secrets, settlement and risk control.

商城後端：帳號、escrow 帳本、媒合狀態機、動態密語、結算、風控

## 職責

商城後端控制面：假名帳號、託管上架、escrow 與餘額帳本、媒合狀態機、動態密語產生、結算放款/退款、風控與竄改回報處置。經 relay-init-gateway 內部 API 下發媒合，不直接碰傳輸層。

## 結構（對照 core / shared / app 分層）

本 repo 是 **app 層（商城後端控制面）**；Python PoC 與 Workers demo 兩套實作並存，正式版以 Workers 線為起點。

```
relay-market-api/
├── workers/            部署版後端（Cloudflare Workers + D1）
│   └── src/            routes（HTTP 轉換）/ services（業務）/
│                       repositories（資料存取）/ db / http / auth
├── relay_market_api/   Python PoC：marketplace（上架/escrow/結算/風控）、
│                       platform（媒合狀態機）、platform_api（HTTP API）、
│                       server_group（§19 證書/epoch）、vendored 共用模組
├── docs/               架構、PRODUCTION-PLAN 主副本、實測報告
├── scripts/            長時間測試等工具
├── tests/              Python smoke test
└── backup-init-templates.json   備援入口模板（無密語，動態產生）
```

| 模組 | 職責 |
|---|---|
| `workers/src/routes/` | HTTP 端點：listings/account/orders/pairing/health |
| `workers/src/services/` | 業務邏輯：媒合、帳本、訂單、節點配置驗證、配對下發 |
| `workers/src/repositories/` + `db/` | D1 資料存取與 schema（本機測試用 memory store） |
| `relay_market_api/marketplace.py` | PoC 託管上架、escrow/餘額、重送、風控 |
| `relay_market_api/platform.py` | PoC 媒合狀態機與結算 |
| `relay_market_api/server_group.py` | §19 成員證書核發/撤銷、epoch/lease 仲裁（vendored） |
| `docs/PRODUCTION-PLAN.md` | 全專案正式化規劃主副本（其他 repo 只連結） |

## 快速開始

```bash
python3 tests/test_smoke.py             # Python PoC smoke
cd workers && npm test                  # Workers 本機測試（node --test，memory store）
# 線上 demo：https://relay-market-api-demo.sitdev002.workers.dev/health
# 部署需 owner 憑證（不入 repo），見 workers/README.md
```

## 與其他 repo 的關係

| Repo | 職責 |
|---|---|
| relay-market-web | 商城前端 |
| relay-market-api | 商城後端 |
| relay-init-gateway | 信令閘道 |
| relay-sdk-core | SDK 共用核心（私有） |
| relay-sdk-server | 加工端 SDK |
| relay-sdk-client | 執行端 SDK |
| relay-demo-server-app | 加工端示意 app |
| relay-demo-client-app | 執行端示意 app（含 Android demo） |

## 狀態

PoC 已拆分進本 repo（`v0.1.0-poc`），機制經本地 PoC 與 smoke test 驗證；尚未發布正式版，介面可能變更。

## Workers demo（正式化第一步）

`workers/`：Cloudflare Workers 版 market-api demo，已部署 https://relay-market-api-demo.sitdev002.workers.dev ，與 relay-market plugin `mode="api"` 對齊。詳見 [workers/README.md](workers/README.md)。

## 文件索引

- [docs/README.md](docs/README.md)：文件總索引
- [docs/PRODUCTION-PLAN.md](docs/PRODUCTION-PLAN.md)：PoC 轉正式規劃（主副本）
- [docs/architecture.md](docs/architecture.md)：後端架構規劃
- [workers/README.md](workers/README.md)：Workers demo 模組與 API
- [docs/gen1-full-flow-test.md](docs/gen1-full-flow-test.md)：初代全流程實測手冊
- [docs/CHANGELOG.md](docs/CHANGELOG.md)：變更歷史

## PoC 程式碼

`relay_market_api/`：marketplace（託管上架/escrow/餘額/重送/風控）、platform（媒合狀態機/結算）、platform_api（HTTP API）。vendored 模組見 [VENDORED.md](VENDORED.md)。測試：`python3 tests/test_smoke.py`。流程動畫見 relay-market-web 的 docs/assets。

## Server 群組證書與 epoch 仲裁（SPEC §19）

商城為 server 群組的信任與 fencing 權威：核發成員證書（seller_id、server_id、server 公鑰、角色 primary/backup、優先序、效期、group_id；新成員需賣家帳號授權 + 商城審核/試連）、移除成員時撤銷證書並輪替群組金鑰（新金鑰 sealed 下發其餘成員）、故障仲裁後核發單調遞增 epoch/lease（舊 epoch 訊息與同 epoch 衝突由 SDK 端拒絕）。介面見 `relay_market_api/server_group.py`（`issue_member_certificate` / `EpochAuthority` / `ServerGroup.remove_member`，vendored 自 relay-sdk-core）；MD5 不用於傳輸，完整性靠 AEAD tag 與簽章。

> Git 規則：動手前先 fetch / pull --rebase 同步、不開分支、不 force push，見 [docs/git-workflow.md](docs/git-workflow.md)。

> 授權：`LICENSE` 目前為 proprietary 佔位（All rights reserved），正式授權方式待 owner 決定；public 前須先定版，勿逕行套用開源授權。

## History / 變更歷史

| 日期 | 版本 | 變更 |
|---|---|---|
| 2026-12-29 | v0.2.0-demo | 再次全測試：PoC 300/300、怪異 480/480、雙層 chain 605/605、fuzz 316/0、plugin 27、Workers 6/6；同 session 30 筆 txn 30/30；線上上架→購買→init 通知→交握→雙層加密 txn→結算 90/10 全流程 PASS；公開 init broker 傳遞不穩定與 EdgeOne 舊 zip 兩項發現，報告 docs/retest-2026-12-29.md |
| 2026-12-29 | v0.1.0-poc | public 前整理：README 補結構圖/模組職責表/快速開始/文件索引、LICENSE 佔位提醒；secret 與 transport 洩漏掃描（見 docs/CHANGELOG） |
| 2026-12-24 | v0.1.0-poc | 初始骨架：README + docs/architecture.md（`e364d2b`） |
| 2026-12-24 | v0.1.0-poc | PoC 拆分進 repo：marketplace/platform/platform_api（託管上架、escrow/餘額、媒合狀態機、結算、風控），vendored 模組見 VENDORED.md（`db5f7cc`） |
| 2026-12-24 | v0.1.0-poc | 補齊 .gitignore、LICENSE 佔位、SECURITY.md、CI workflow、版本 badge（`0c1eb25`） |
| 2026-12-24 | v0.1.0-poc | SPEC §19 server 群組：成員證書核發、移除撤銷+群組金鑰輪替、epoch/lease 仲裁（`d337ecc`） |
| 2026-12-24 | v0.1.0-poc | README History 章節 + docs/CHANGELOG.md；修正狀態敘述與文件索引 |
| 2026-12-24 | v0.1.0-poc | PRODUCTION-PLAN 主副本入 git：docs/PRODUCTION-PLAN.md，之後每次更動 commit+push |
| 2026-12-24 | v0.2.0-demo | Workers 後端 demo 上線 relay-market-api-demo.sitdev002.workers.dev：模組化 routes/services/repositories、上架/下單/狀態/重送/餘額、CORS 限宿主、mock 媒合推進；D1 schema 已備待 token 補 D1 Edit，先用 Durable Object 持久化（見 workers/） |
| 2026-12-24 | v0.2.0-demo | 切換 D1 `relay-market-demo`：schema/種子套用 remote、binding `DB`、移除 Durable Object store；補節點配置複檢/試連與逾時立即退款端點，線上全流程驗證（開戶 1000→結算→逾時重送→餘額 780） |

| 2026-12-24 | v0.3.0-plan | 完整流程缺失審查 docs/flow-gap-audit.md + PRODUCTION-PLAN v0.3 §8 |
| 2026-12-25 | v0.3.0-plan | 第一代驗證平台評估 docs/gen1-validation-platform.md：SQLite/Room3/D1 分工、完整流程測試規劃 |
| 2026-12-25 | v0.3.0-plan | EdgeOne Makers 評估補入 gen1 文件：靜態/API 備援對照採用、gateway/broker/權威帳本不採用、PG Beta vs D1、區域與資料落地風險 |
| 2026-12-24 | v0.1.0-poc | Git 工作規則：fetch/pull 先行、不開分支（docs/git-workflow.md） |

| 2026-12-25 | v0.2.0-demo | CORS 放行 EdgeOne 備援部署點（exact + `relay-market-demo-*.edgeone.dev` pattern，萬用字元只比對一段）：初代驗證公開 Demo 雙部署點（Pages + EdgeOne）共用同一 Workers+D1，雙邊購買結算驗證，Workers 已部署 |

| 2026-12-25 | v0.2.0-demo | 初代全流程橋接：購買觸發 gateway dispatch 媒合通知到 init 等待 topic（手機 SDK 內建 init 自動 ack/交握/demo/回報結算），配對碼輔助領取；雙網站+本地雙 SDK 實例全流程實測 PASS，手冊與全測報告 docs/gen1-full-flow-test.md、docs/gen1-full-test-report.md |

| 2026-12-25 | v0.2.0-demo | 多輪長時間測試（issue #13）：scripts/long_run_test.py 首批 30 輪怪異/fuzz + 10 輪全流程，100/100 suite-runs PASS（40,320 案例執行）；cron 每小時一輪跑一天至 2026-12-26 22:38 自動彙總，報告 docs/long-run-test-report.md |

| 2026-12-27 | v0.2.0-demo | 多輪長時間測試結案（issue #13）：首批+一天排程全程 199/199 suite-runs PASS（78,620 案例執行，0 失敗），彙總更新 docs/long-run-test-report.md，cron relay-long-run-test 移除 |
| 2026-12-27 | v0.3.0-plan | 多輪長跑第二天啟動（issue #13）：首批 3 輪 10/10 PASS，cron 每小時一輪至 2026-12-28 01:38 彙總 |
| 2026-12-28 | v0.3.0-plan | 多輪長跑第二天結案（issue #13）：113/113 suite-runs PASS（43,876 案例執行，0 失敗；兩天合計 312/312、122,496 筆），彙總 docs/long-run-test-report.md，cron relay-long-run-test-day2 移除 |

完整紀錄見 [docs/CHANGELOG.md](docs/CHANGELOG.md)。PoC 轉正式規劃主副本見 [docs/PRODUCTION-PLAN.md](docs/PRODUCTION-PLAN.md)。
