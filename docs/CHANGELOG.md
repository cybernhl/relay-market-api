# relay-market-api CHANGELOG

## v0.1.0-poc（2026-12-24）

- 2026-12-24：PRODUCTION-PLAN 主副本入 git（docs/PRODUCTION-PLAN.md）；慣例：plan 每次更動 commit+push、同步 History/CHANGELOG，其餘 repo 只連結不複製

- 2026-12-24：README History 章節 + docs/CHANGELOG.md；修正狀態敘述與文件索引
- 2026-12-24：SPEC §19 server 群組：成員證書核發、移除撤銷+群組金鑰輪替、epoch/lease 仲裁（`d337ecc`）
- 2026-12-24：補齊 .gitignore、LICENSE 佔位、SECURITY.md、CI workflow、版本 badge（`0c1eb25`）
- 2026-12-24：PoC 拆分進 repo：marketplace/platform/platform_api（託管上架、escrow/餘額、媒合狀態機、結算、風控），vendored 模組見 VENDORED.md（`db5f7cc`）
- 2026-12-24：初始骨架：README + docs/architecture.md（`e364d2b`）

> 本 repo 全程 private；授權方式待定（見 LICENSE 佔位）。
