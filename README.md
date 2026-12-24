# relay-market-api

[![CI](https://github.com/cybernhl/relay-market-api/actions/workflows/ci.yml/badge.svg)](https://github.com/cybernhl/relay-market-api/actions/workflows/ci.yml)

Version: `v0.1.0-poc`（PoC 階段，介面可能變更）

Marketplace backend — accounts, escrow ledger, matching state machine, dynamic secrets, settlement and risk control.

商城後端：帳號、escrow 帳本、媒合狀態機、動態密語、結算、風控

## 職責

商城後端控制面：假名帳號、託管上架、escrow 與餘額帳本、媒合狀態機、動態密語產生、結算放款/退款、風控與竄改回報處置。經 relay-init-gateway 內部 API 下發媒合，不直接碰傳輸層。

## 與其他 repo 的關係

| Repo | 職責 |
|---|---|
| relay-market-web | 商城前端 |
| relay-market-api | 商城後端 |
| relay-init-gateway | 信令閘道 |
| relay-sdk-core | SDK 共用核心（私有） |
| relay-sdk-server | 加工端 SDK |
| relay-sdk-client | 執行端 SDK |

## 狀態

PoC 規劃中：機制已在本地 PoC 驗證，本 repo 為正式拆分骨架，尚未發布。

## 文件

見 [docs/](docs/README.md)。

## PoC 程式碼

`relay_market_api/`：marketplace（託管上架/escrow/餘額/重送/風控）、platform（媒合狀態機/結算）、platform_api（HTTP API）。vendored 模組見 [VENDORED.md](VENDORED.md)。測試：`python3 tests/test_smoke.py`。流程動畫見 relay-market-web 的 docs/assets。
