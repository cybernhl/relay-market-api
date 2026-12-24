# Vendored modules

`common/camouflage/peer/init_brokers/cover_traffic` 為 relay-sdk-core 的副本，`init_gateway/dynsec` 為 relay-init-gateway 的副本（PoC 拆分期 vendored，正式版改以套件依賴）。商城後端經 InitGateway 介面下發媒合/接收回報，不直接處理傳輸細節。

`server_group`（SPEC §19 server 群組容錯）亦為 relay-sdk-core 副本。
