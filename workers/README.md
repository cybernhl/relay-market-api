# relay-market-api demo（Cloudflare Workers）

已部署：https://relay-market-api-demo.sitdev002.workers.dev（`/health` 看狀態）

模組化、單一職責（Sit 原則）：

```
src/index.js        Worker 入口（CORS/schema/路由/錯誤）
src/router.js       路由表
src/app.js          組裝層 repositories -> services
src/routes/         health/listings/account/orders（只做 HTTP 轉換）
src/services/       account/listing/order/matching/ledger/nodeConfig（業務邏輯）
src/repositories/   accounts/listings/orders/ledger（資料存取）
src/db/             schema(D1)/memory（本機測試）
src/http/           cors/responses/errors
src/auth/           demoAuth（宿主 token -> 假名帳號）
schema.sql          D1 schema：accounts/listings/orders/escrow_ledger
test/               node --test 本機測試
```

API（與 relay-market plugin `mode="api"` 對齊）：
- `GET /api/marketplace/listings`、`POST /api/marketplace/listings`（上架）
- `GET /api/marketplace/account`（餘額/託管）
- `GET|POST /api/marketplace/orders`、`GET /api/marketplace/orders/:id`
- `POST /api/marketplace/orders/:id/resend`（逾時重送，上限 3 次）、`POST /api/marketplace/orders/:id/refund`（逾時立即退款）
- `POST /api/marketplace/listings/validate-config`、`POST /api/marketplace/listings/test-connection`（節點配置複檢/demo 試連，不存密鑰）
- Auth：`Authorization: Bearer <宿主 token>`（demo 直接映射假名帳號，首次自動開戶餘額 1000）
- CORS 限 `ALLOWED_ORIGINS`（Cloudflare Pages 主站 + EdgeOne 備援站 `relay-market-demo-*.edgeone.dev` pattern）+ localhost
- Mock 媒合推進：`MATCH_STEP_MS`（預設 1200）一步；離線逾時→重送/自動退款回餘額；結算賣家 90%/平台 10%，每筆寫 escrow ledger

儲存：Cloudflare D1 `relay-market-demo`（binding `DB`，schema.sql 已套用 remote）；
accounts/listings/orders/escrow_ledger 全走 D1 SQL。先前 Durable Object demo store 已移除並以
migration v2 刪除 class；未綁 DB 的本機 node test 使用 in-memory store。

部署：`set -a; . ~/.config/relay/cloudflare.env; set +a; npx wrangler deploy`（憑證不入 repo）
