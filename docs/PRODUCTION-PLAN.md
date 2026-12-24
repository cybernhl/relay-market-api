# PoC 轉正式規劃（PRODUCTION-PLAN）


> **慣例（2026-12-24 Sit 指示）**：本檔主副本在此（relay-market-api `docs/PRODUCTION-PLAN.md`），以 git 版為準；plan 每次更動都必須 commit（message 說明變更）+ push，並同步 README History 與 docs/CHANGELOG.md。其餘 7 repo 只放連結，不複製內容，避免漂移。本機 `~/workspace/api-relay-mqtt-ssh/PRODUCTION-PLAN.md` 為工作副本，與 git 版不一致時以 git 版為準。
- 版本：v0.3（2026-12-24，含 §7 Sit 17:44 指示與 §8 流程缺失審查）
- 定位：**匿名撮合商城平台**，以 plugin / library 形式嵌入宿主商城（XX 商城的附加小賣店/功能），其他專案可 import 同一套元件開自己的媒合專區。
- 依據：`SPEC.md`（§18.6–§18.16 商城流程、§19 server 群組、HiveMQ/EMQX/全外部實測紀錄）、`provider-price-comparison.md`（2026-12-23 查核，價格需於承諾前重查）。
- 原則：未經 Sit 決定的事項一律標「待決」，不寫成既定事實。PoC 已證明的與未證明的分開標示。

---

## 1. 現況盤點（2026-12-24）

### 1.1 已完成且有驗證證據

| 項目 | 狀態 | 證據 |
|---|---|---|
| 核心架構 | 兩段式加工定版：server（client1）加工請求/回應回 KV，client（client2）以自身網路實際打出 API；server 不碰目標 API | SPEC §1–§17；PoC e2e |
| 商城媒合流程 | §18.6 流程實作：賣家上架託管 broker-real 配置+密語 → 付款呈現 → 買家買 sealed init 入口 → topic1 媒合訊息 → 雙 ack → broker-real 交握 → 雙完成回報 → 暫離 init → SESSION_ACTIVE → 結算 | 商城 e2e 78/78 |
| 錯誤處理 | §18.7 缺漏處理、§18.8 限時未完成作廢退款回帳戶餘額、§18.9 動態密語+重送（60s 冷卻、最多 3 次） | e2e 失敗情境全覆蓋（賣家離線/錯密語/ack 逾時/交握失敗/單方回報） |
| Init 韌性 | §18.10 SDK 內建初始 init + 備援切換、§18.11 五項簽章驗證、§18.12 竄改強制回報、§18.13 Init Gateway 獨立模組、§18.14 公開 broker 測試+範本匯入匯出 | e2e 78/78；公開 EMQX 雙 broker 切換實測 |
| 偽裝/掩護 | §18.15 偽裝層、§18.16 cover traffic，皆預設關閉、env 開啟 | unit + 啟用 e2e 78/78；膨脹約 3.5–3.7x |
| Server 群組 | §19 多 client KV、備援群組、成員證書、epoch fencing、client 自動 failover 換鑰 | server_group 51 tests；HiveMQ 實測 15/15；EMQX 實測 15/15 |
| 加密 | Ed25519 身分 + X25519 ephemeral + HKDF + ChaCha20-Poly1305 AEAD；解密錯誤零容忍（中止、撤銷、重配新 match、strike） | SPEC §16；e2e |
| 測試總量 | PoC `run_all.sh`：unit 148 + server_group 51 + e2e 23 + 商城 e2e 78 = **300 passed / 0 failed** | 2026-12-24 多次全綠 |
| 外部 broker 實測 | HiveMQ Cloud Serverless（既有 cluster，2026-12-31 退役）：連通 PASS、商城主流程 PASS、resend 情境曾逾時（根因未定）；EMQX Cloud Serverless（API_Relay / RealBrokerEMQX，us-east-1，spend limit $0）：連通 PASS、§19 15/15、商城 e2e 78/78 含 resend | `hivemq-test-log.txt`、`emqx-test-log.txt`（皆無密碼） |
| 全外部流程 | init=公開 EMQX + broker real=EMQX Cloud，本機零 broker，13/13 PASS；竊聽只見 sealed；下單→SESSION_ACTIVE 13.3s（多為公開 init TLS 握手重試） | `full-external-test-log.txt` |
| 供應商比價 | 客戶自備首選 AWS IoT Core（單 seat 約 US$0.81/月）、中國大陸替代 EMQX Serverless（約 US$0.45/月）、平台供應自架 VPS/AWS、HiveMQ Starter 僅適合共享 | `provider-price-comparison.md`（2026-12-23 價格） |

### 1.2 Repo 與部署現況（8 個 repo，皆 private）

| Repo | 內容 | 狀態 |
|---|---|---|
| relay-market-web | 商城前端 + plugin + demo | PoC 前端已拆入；**plugin demo 已部署 Cloudflare Pages：https://relay-market-demo.pages.dev/**（2026-12-24，根目錄入口頁 + `/demo/` 宿主頁 + `plugin/relay-market.js`，驗證 200） |
| relay-market-api | 商城後端（帳號、escrow 帳本、媒合狀態機、動態密語、結算、風控） | PoC 模組拆入，JSON 帳本、無正式 auth/DB |
| relay-init-gateway | Init Gateway（信令、簽章下發、備援切換、ack/完成/竄改回報接收） | PoC 模組拆入，同 process 模組型態 |
| relay-sdk-core | 共用核心（envelope、交握、E2E 加密、session 狀態機、傳輸抽象） | PoC 模組；跨 repo 以 vendored 副本同步 |
| relay-sdk-server | Server SDK（加工端 callback） | Python facade，公開介面無傳輸字眼 |
| relay-sdk-client | Client SDK（執行端） | Python facade，含 dry-run |
| relay-demo-server-app | 應用層示意：只用 server SDK 公開介面 | smoke PASS |
| relay-demo-client-app | 應用層示意：只用 client SDK 公開介面 | smoke PASS |

- 6 個原始 repo 全 private、動畫照放為 Sit 2026-12-24 決定；公開化前須重做無傳輸細節版動畫。
- 每 repo 有 README（含 History 章節）、docs/CHANGELOG.md、CI workflow、LICENSE（proprietary 佔位，授權待決）、SECURITY.md。
- Cloudflare Pages 部署憑證存本機 `~/.config/relay/cloudflare.env`（600），不進 repo；後續 demo 更新由 Muse 用 wrangler 推。
- EMQX/HiveMQ 測試憑證存本機 600 env 檔，不進 repo/log；HiveMQ env 於 2026-12-31 退役後刪除（既定承諾）。

### 1.3 PoC 已知簡化（正式化必須補的洞）

- 身分預先配置，模擬註冊；無正式帳號系統、KYC、session token。
- 單機 JSON 帳本；無 DB、無交易一致性、無帳本稽核。
- 後端 API 無 auth；前端唯讀/示意互動為主。
- 加工內容僅範例（加 header、HMAC、注入 token、改 JSON），secret 硬編碼範例值；**真實加工邏輯未定**。
- SDK 為 Python PoC 模組/facade，非封裝套件；未做 Android AAR / iOS XCFramework；全外部測試跑的是 PoC 模組，非自 SDK repo 安裝的套件。
- 跨 repo vendored 副本同步，非正式套件依賴；完整 e2e 只在 PoC 目錄，未拆入 repo/獨立整合測試 repo。
- 無大 payload 分塊（256KB 上限提案）、無 streaming（SSE/WebSocket/大檔下載不支援，v1 全緩衝）。
- 無 SSH 第二傳輸實作（僅傳輸抽象預留）。
- session 續期、idle/duration 觸發未全測（`max_txns` 已測）；多 match 路由未做。
- DNS rebinding 解析檢查未做；本機 HTTP 入口 token 為 PoC 級。
- bootstrap 配置保護僅 XOR+base64 混淆，正式需 keystore/簽章配置。
- 公開 init broker 無 ACL/SLA、retained 不可靠、TLS 握手逾時頻繁，僅供測試。
- GitHub Actions CI 實際結果 private repo 外部不可見，待 Sit 確認或提供 log。
- relay-sdk-client 的 GitHub Description 手動補上與否未確認。

---

## 2. 目標架構

```text
宿主商城（XX 商城 / 其他專案）
├─ 前端：<relay-market> Web Component plugin（relay-market-web 產出）
│        宿主提供 token、主題色、錢包 callback；事件 relay-market:order
├─ 後端：JS SDK / API client（封裝 relay-market-api，宿主不碰媒合狀態機）
└─ 會員/錢包/儲值/客服/法務主體：宿主既有（共用或介接，待決）

平台營運（我們）
├─ relay-market-api（正式服務）：帳號映射、escrow 帳本、媒合狀態機、
│  動態密語、結算、風控、爭議；只存 hash 收據與計量，不存 API body/token
├─ relay-init-gateway（獨立部署）：init broker 連線管理、簽章媒合下發、
│  備援 init 切換、ack/完成/竄改回報接收、心跳/presence；後端不直碰 MQTT
├─ init broker：自架（VPS Mosquitto dynsec 或等效）為正式主 init，
│  備援清單簽章下發；公開免費 broker 僅測試
└─ broker real 供應：客戶自備（平台範本配置授權）為主，平台指派；
   平台不養 fleet（可選供應模式保留）

雙端 SDK（整合方 import，公開介面不露傳輸）
├─ relay-sdk-core（private）：envelope、交握、E2E 加密、狀態機、傳輸抽象
├─ relay-sdk-server：加工端 callback（prepare-request / process-response）
├─ relay-sdk-client：執行端（送請求、收加工後回應）
└─ relay-demo-server-app / relay-demo-client-app：應用層範例，只用公開介面
```

設計不變式（PoC 已驗證，正式化不得破壞）：

1. 兩段式加工：server 加工、client 執行；server 不接觸目標 API，實際 egress IP 為 client 端。
2. 一次 match = 持續 session、多筆 txn；ack/交握/完成回報由 SDK 內部接管，無公開介面。
3. 限時未收到雙完成回報即作廢，退款回買家帳戶餘額；重送發新 init+topic+密語，舊參數作廢。
4. 加密嚴格：Ed25519 + X25519 ephemeral + HKDF + AEAD；解密錯誤零容忍、重配必為新 match、strike 歸責。
5. 備援 init 資訊五項驗證（平台簽章、收件綁定、防重放、TLS 指紋、連通探測）後才儲存切換；驗證失敗必須回報商城。
6. Server 群組：session key 不在群內明文共享，failover 重新交握換鑰；epoch fencing 防 split-brain；新 server 須持商城簽發成員證書。
7. 公開介面/文件/錯誤/預設 log 不出現 mqtt/broker/topic/QoS 等傳輸字眼（座位擁有者匯入自有雲帳號範本者除外，該情境無法隱藏 IoT 形狀）。
8. 前後端分離：前端只呼叫後端 HTTPS API；簽章金鑰、dynsec 管理、付款金鑰只在後端。

---

## 3. 分階段里程碑

### Phase 0 — 決策定版（所有後續階段的前置）

工作項（皆待 Sit 決策，見 §5 清單）：

- seat 效期：單次 match / 月租 / 兩者並行（demo NT$10 僅單次短 session 成立，月租低於成本地板）。
- 定價與抽成：媒合費、session 時間、txn 數、流量計價組合；PoC 範例值為商城 escrow 賣家 90%/平台 10%、原始 session PoC server 70%，皆未定版。
- 加工內容：簽章、token 注入/替換、body 轉換、回應解密等實際邏輯與目標 API 型態、payload 大小、是否需 streaming。
- 錢包歸屬：宿主錢包 callback 扣款 vs 平台帳本；帳戶餘額效期/提領規則；escrow 放款時點（預設 session 結束對帳後，替代為媒合完成時）。
- 媒合條件欄位、買家是否也須自備 broker、儲存模式 A/B、商品型態（seat/加工 session/數位商品）。
- 賣家保證金實際扣款 vs 信譽點數（PoC 為信譽扣點）。
- 授權模式（8 repo 目前 proprietary 佔位）。

驗收標準：上述決策寫入 SPEC 對應章節並標日期；未決項明確保留待決，不阻塞 Phase 1 的介面定版部分。

風險：決策未定就先寫死計價/帳本，後續重工。依賴：Sit 決策。

### Phase 1 — 前端 plugin 正式化（relay-market-web）

工作項：

- `<relay-market>` Web Component 介面定版：屬性（mode、api-base、主題 CSS 變數）、宿主介面（tokenProvider、wallet.charge/refund、事件）、錯誤碼中立化。
- 畫面補齊：上架列表/詳情/下單/訂單狀態/重送/餘額/賣家上架表單/買賣家雙視角；mock 與真 API 雙模式維持，mock 僅 demo。
- 視覺與宿主商城對齊方式文件化（CSS 變數表、範例宿主頁）；無障礙與行動版排版。
- plugin 打包與版本發布方式（靜態檔 + 版本號、CDN/自架兩種載入範例）；demo 持續部署 Cloudflare Pages。
- JS SDK（宿主後端/前端呼叫 market-api 的封裝）介面草案。

驗收標準：demo 站可完整演上架→購買→媒合→結算/逾時退款/重送；plugin/demo/docs 無傳輸字眼（CI 檢查）；宿主嵌入範例一行 script + 標籤可跑；介面文件與實作一致。

風險：介面定版前宿主需求未明，預留錢包雙模式（宿主 callback / 平台帳本）。依賴：Phase 0 錢包歸屬方向（可先預留雙模式不阻塞）。

### Phase 2 — 後端 API + DB + auth + escrow 帳本（relay-market-api）

工作項：

- 正式服務化：API 版本化、auth（宿主 token 驗證/OIDC、RBAC）、rate limit、CORS 限宿主網域、audit log。
- DB 取代 JSON 帳本：帳號映射、商品/seat、訂單狀態機、escrow 帳本（複式記帳或等效稽核設計）、餘額、結算、爭議、strike、竄改回報；交易一致性與冪等鍵（防重複售出、付款競態）。
- 媒合狀態機持久化與重啟恢復（PoC 已有雛形，正式化為 DB 狀態 + 事件）。
- server 群組成員證書發行/epoch 仲裁/撤銷的 HTTP endpoint（§19 目前僅模組介面）。
- 計量與收據對帳：雙端簽章 hash 收據、結算彙總、爭議凍結。
- 備份/還原、migration、環境分離（dev/staging/prod）。

驗收標準：商城 e2e 改跑正式 API+DB 全綠；帳本對帳測試（escrow 進出、退款回餘額、結算抽成）數字閉合；未授權存取與跨帳號存取測試拒絕；重啟後進行中訂單可恢復或正確作廢退款。

風險：金流一致性是最高風險區，帳本設計需先於功能擴充。依賴：Phase 0 定價/抽成/錢包歸屬/放款時點。

### Phase 3 — Gateway + broker 正式環境（relay-init-gateway）

工作項：

- Init Gateway 獨立部署與擴展：多 init broker 連線、簽章下發、ack/完成/竄改回報 intake、presence、斷線重連與計時暫停。
- 正式 init broker：自架 VPS（Mosquitto dynsec 或等效）+ TLS + ACL 最小權限；備援 init 清單與簽章下發流程；公開 broker 僅保留測試範本且正式環境停用。
- broker real 供應正式化：客戶自備範本（AWS IoT Core 優先，HiveMQ/EMQX/Mosquitto 變體）、seat 試連驗證、每交易短效憑證、結束/失敗撤銷；外部 broker 無 dynsec 時的即時踢除限制文件化。
- 監控告警：媒合成功率、逾時率、init 連線健康、竄改回報量。
- EMQX Cloud 保留為外部實測 broker（spend limit $0）；HiveMQ 退役後 env 刪除；是否建亞太區 deployment 待 Sit 決定（目前 us-east-1，Sit 已言先不管延遲）。

驗收標準：全外部流程改跑正式 init + 客戶自備 broker real 全綠；init 故障切備援、備援全滅回初始的 e2e 通過；憑證撤銷後舊憑證不可連（實測）；竄改回報進風控佇列。

風險：客戶自備 broker 品質參差（延遲、撤銷行為差異，HiveMQ resend 逾時即例）；範本匯入流程需真帳號驗證（AWS 尚未實測）。依賴：Phase 2 API（gateway 事件介面）、Phase 0 供應模式確認。

### Phase 4 — SDK 封裝（core/server/client + demo apps）

工作項：

- vendored 副本改正式套件依賴；完整 e2e 拆入整合測試（repo 或獨立整合 repo，待決）。
- Android AAR（Kotlin）為首要封裝：foreground service、電池最佳化白名單、Android 14+ FGS 型別與 Android 15 dataSync 時限處理；bootstrap 配置改 keystore/簽章配置。
- 加工 callback 介面依 Phase 0 加工內容定版；大 payload 分塊（seq/total/sha256）與上限策略；streaming 是否支援待決。
- demo apps 改用封裝後 SDK 安裝驗證（非 PYTHONPATH/PoC 模組），證明整合方路徑。
- iOS（前景限定）/ESP32（Lite）為後續 tier，能力宣告與媒合上限對齊，不與首版綁定。

驗收標準：demo app 以正式套件安裝跑通全流程（含 failover、重送、竄改回報）；公開介面/文件/log 無傳輸字眼檢查通過；真機（主流 Android）常駐與媒合實測。

風險：Android 背景限制與廠商殺後台；加工內容未定會拖介面定版。依賴：Phase 0 加工內容、Phase 2/3 正式環境可供 SDK 對接。

### Phase 5 — 安全 / 風控 / 合規

工作項：

- 安全審查：交握 transcript 綁定、seq/nonce、SSRF 防護（allowlist、私網拒絕、redirect/DNS rebinding）、本機入口 auth、token 短效化。
- 風控：新帳號限額、strike/竄改回報處置與真金流/額度連動、異常媒合偵測、賣家保證金機制（依 Phase 0）。
- 合規：匿名邊界文件化（對彼此假名、對付款/稅務實名）、內容規範與下架、log 保留、身分驗證與付款合規、座位擁有者知情同意（連線 metadata 可見）。
- 偽裝層/cover traffic 是否預設開啟的政策決定（目前預設關）；公開 broker 流量規則與濫用封鎖風險評估。

驗收標準：安全檢查清單逐項有測試或文件證據；風控處置可實際凍結/限額；合規文件經 Sit 確認。

風險：持有他人資金的法務主體與監管要求；匿名定位與合規的張力。依賴：Phase 0 商業模式、Phase 2 帳本。

### Phase 6 — 上線營運

工作項：

- 宿主商城正式嵌入上線（plugin 版本釘選、回滾方式）、客服/爭議處理流程、對帳與結算作業節奏。
- 監控/告警/值班、容量與成本監看（broker 供應成本、init 自架成本）、備援演練。
- 版本發布節奏：plugin/API/SDK 相容矩陣、棄用政策。
- 成長決策點：第二宿主導入、SSH 第二傳輸、平台供應 fleet 是否啟用、iOS/ESP32 tier。

驗收標準：首個宿主真實交易閉環（上架→付款→媒合→結算/退款）且對帳無差異；事故回滾演練完成。

風險：冷啟動供給（賣家在線率）與媒合成功率。依賴：Phase 1–5。

---

## 4. 技術選型建議（待 Sit 確認者標示）

| 領域 | 建議 | 理由/備註 |
|---|---|---|
| 前端 plugin | Web Component（已採，demo 已部署） | 框架無關、宿主零綁定；樣式 CSS 變數對齊 |
| demo/靜態部署 | Cloudflare Pages Free（已採） | private repo 可連、靜態流量不限、500 builds/月、單檔 25MiB；商業用途允許 |
| 後端語言/框架 | 待決：延續 Python（PoC 資產）或另選 | PoC 全 Python，延續可最大化重用；正式框架選型 Phase 2 前定 |
| DB | 待決：關聯式 DB（帳本/狀態機交易一致性） | JSON 帳本不可上正式；具體產品 Phase 2 前定 |
| Init broker | 自架 Mosquitto dynsec（VPS 約 US$4–6/月）+ 備援清單 | 公開 broker 無 ACL/SLA 已實證不可正式用 |
| broker real 供應 | 客戶自備 AWS IoT Core 優先（範本匯入、單 seat 約 US$0.81/月）；EMQX Serverless 為替代/實測 | 2026-12-23 比價，承諾前重查價格 |
| 加密 | 維持 Ed25519 + X25519 + HKDF + ChaCha20-Poly1305，不回 RSA | 前向保密、避 padding oracle；預留 ML-KEM 混合協商 |
| SDK 首要平台 | Android AAR（主流 Android 為開發目標） | iOS 前景限定、ESP32 Lite 後續 |
| 傳輸 | MQTT 現行；SSH 第二傳輸保留抽象，實作待決 | 公開介面不露傳輸 |

---

## 5. 待 Sit 決策清單（未決，不預設答案）

1. seat 效期：單次 match / 月租 / 兩者並行。
2. 定價組合與抽成比例；escrow 與預付計量並行或擇一。
3. 加工內容與目標 API 型態、payload 大小、streaming 需求。
4. 錢包歸屬（宿主 callback / 平台帳本）、餘額效期與提領、escrow 放款時點。
5. 媒合條件欄位；買家是否也須自備 broker；儲存模式 A/B；商品型態範圍。
6. 賣家保證金：真扣款或信譽點數。
7. 授權模式（8 repo proprietary 佔位中）。
8. 後端語言/框架與 DB 選型（Phase 2 前）。
9. 完整 e2e 歸屬：拆入各 repo 或獨立整合測試 repo。
10. EMQX 是否另建亞太區 deployment（目前 us-east-1）；EMQX Gateway 帳號是否新增。
11. 偽裝層/cover traffic 預設開關政策；真詞表偽裝是否投入。
12. SSH 第二傳輸是否排入；AWS IoT 範本真帳號實測時機。
13. 回應加工失敗 fallback：502（提案）或原始回應。
14. 無 session 時本機 HTTP 行為：503 或觸發媒合。
15. relay-sdk-client GitHub Description 是否已手動補上；CI Actions 實際狀態確認。

---

## 6. 推進順序建議

Phase 0 決策與 Phase 1 介面定版可並行（plugin 預留錢包雙模式）；Phase 2 帳本設計先於功能擴充；Phase 3 與 Phase 4 互為對接面，正式 init 環境先行可讓 SDK 真機測試有穩定目標；Phase 5 檢查清單應在 Phase 2/3 設計期就對照，而非上線前補做。

---

## 7. Sit 2026-12-24 17:44 指示更新（v0.2）

### 7.1 後端正式化 demo 架設推薦

免費額度查核 2026-12（供應商文件/彙整，承諾前重查）：

| 選項 | 免費額度 | 限制 | 適合度 |
|---|---|---|---|
| **Cloudflare Workers + D1（首選 demo）** | Workers 10 萬請求/日；D1 讀 500 萬列/日、寫 10 萬列/日、儲存 5GB（單庫 500MB） | CPU 10ms/請求（等網路/DB 不計）；超額當日擋下；無長駐 process，不能自架 broker/gateway 長連線 | 與 Pages 同帳號同 token 體系、零睡眠冷啟、demo 流量遠低於額度；API+帳本 demo 首選 |
| VPS Docker（自架） | 無免費（約 US$4–6/月起） | 需維運/備份/安全更新 | market-api + init-gateway + Mosquitto dynsec 可同機；正式環境與 gateway 長連線的歸宿 |
| Render Free | web service 750 小時/月、512MB；Postgres 1GB | 閒置 15 分鐘睡眠、喚醒約 1 分鐘；免費 Postgres 30 天到期刪除；流量 5GB/月 | 可跑 Python 後端 demo，但睡眠與 DB 到期不適合媒合即時性 |
| Railway Free | 每月 US$1 credit（新帳號另有 30 天 US$5 trial） | 閒置睡眠；US$1 不足以常駐；額度用完停到下月 | 小型排程/試用，不適合常駐 API |
| Fly.io | 新帳號無免費層，僅短期 trial（約 US$1/7 天）；加卡 US$5/月額度 | 超額整月計費；需綁卡 | 可常駐但非真免費 |

**首選：第一代 demo 後端用 Cloudflare Workers + D1**（與已部署 Pages demo 同帳號，plugin `mode="api"` 直接對接，CORS 限宿主網域）；Init Gateway 長連線不放 Workers，demo 階段 gateway 以本機/輕量 process 連公開 init（§7.2）。**升級觸發**：日請求逼近 10 萬、CPU 10ms 不足（重加密/對帳批次）、需長駐 gateway/自架 init 時，整組搬 VPS Docker（API+gateway+Mosquitto dynsec 同機），DB 遷移路徑 D1(SQLite)→Postgres 預先以標準 SQL 寫法保留。

### 7.2 媒合基礎設施第一代 demo：公開免費 init broker

Sit 決定：第一代 demo init broker 先用公開免費（`broker.emqx.io:8883` TLS，備援 `broker-cn.emqx.io`，範本見 §18.14），不先自架。

防護（PoC 已實證，demo 沿用）：
- 隨機不可猜 topic（namespace+topic1 皆隨機）+ sealed body（AEAD），wildcard 竊聽只見密文（全外部實測 13/13）。
- 平台簽章媒合訊息、雙 ack、雙完成回報、限時作廢退款、重送發新 topic+密語（§18.6–§18.9）。
- 備援 init 簽章下發與五項驗證切換、驗證失敗強制回報（§18.10–§18.12）；retained 不可靠，不依賴 retained，雙端在線或重送補齊。
- init 連線 3 次重試（公開 broker TLS 握手逾時頻繁，全外部實測下單→SESSION_ACTIVE 13.3s 多為此因）。
- 偽裝層/cover traffic 可選開啟（預設關，§18.15/§18.16），公開 broker 注意流量規則與濫用封鎖風險，頻率硬上限。

升級自架觸發條件（任一成立即啟動 VPS Mosquitto dynsec 自架 init）：
1. 開始收真錢/真實宿主上線（demo 轉正式營運）。
2. 媒合逾時率因公開 broker 握手/延遲超過可接受門檻（建議監看：下單→SESSION_ACTIVE p95、init 連線失敗率）。
3. 需要 ACL/即時踢除/稽核 log（公開 broker 無 ACL/SLA）。
4. 公開 broker 政策變更、封鎖或長期不穩。

### 7.3 broker real 供應模式：前端輸入/匯入介面與格式正規化

前端 plugin 新增賣家供應設定介面（Phase 1 併入，後端 Phase 2/3 對接）：

- **輸入方式**：表單填寫、貼上文字（連線字串/JSON）、檔案匯入（JSON/YAML/憑證檔）三種並行。
- **格式檢查與 re-format（正規化）**：各供應商格式統一轉內部標準結構 `{provider, host, port, transport(tls/wss), username, secret_ref, client_cert_ref, ca_fingerprint, topic_prefix, region, expiry}`：
  - AWS IoT Core：endpoint + Thing/憑證 + policy topic 範圍；範本匯出/匯入（CloudFormation 輸出貼回解析）。
  - HiveMQ Cloud / EMQX Cloud：host:8883 + 帳密；EMQX 另支援帳號清單匯入。
  - 自架 Mosquitto：host/port/TLS CA/帳密或 mTLS 憑證。
  - 通用連線字串：`mqtts://user:pass@host:8883` 等解析正規化；欄位缺失/格式錯誤即時標示並給修正建議，不 silently 猜測。
- **試連驗證後才上架**：後端以正規化配置試連（連通、TLS 指紋、topic 權限、MQTT5、QoS1），通過才 PRESENTED；失效/到期自動下架（§18.7 既有規則）。
- **密鑰不落前端**：前端只收輸入並以 TLS 直送後端，secret/私鑰不存 localStorage、不回顯、不進 log；後端加密託管（KMS/等效），每交易發短效憑證、結束撤銷，賣家原始配置不直接下發買家。
- 匯入範本下載：平台提供各供應商範本包（seat 範本產生器既有：Mosquitto/HiveMQ ACL、AWS policy/CloudFormation），賣家在自有帳號執行後把輸出匯回，介面引導逐步完成。

### 7.4 SDK 封裝同步：KMP + Ktor，必要時 Rust core

Sit 指示：SDK 封裝與前端/後端同步推進，技術棧定為 **Kotlin Multiplatform (KMP) + Ktor**，必要時 Rust core。

- **模組切分**（對應現 3 repo）：
  - `relay-sdk-core`（KMP commonMain）：envelope/KV 正規化、媒合狀態機、交握 transcript、epoch fencing、server 群組 KV、偽裝/cover；傳輸抽象介面（MQTT 現行、SSH 預留）。
  - `relay-sdk-server` / `relay-sdk-client`（KMP）：公開 callback/API，Android AAR + iOS XCFramework + JVM jar 同源產出；公開介面無傳輸字眼。
  - 平台層（expect/actual）：Android foreground service/電池白名單/Keystore、iOS 前景限定與 Keychain、JVM 桌面/伺服器。
  - 網路：Ktor client（HTTP 兩段式執行端）+ MQTT client 抽象（各平台實作或 KMP MQTT 函式庫評估）。
- **Rust core（必要時）**：加密（Ed25519/X25519/HKDF/AEAD）與狀態機若需跨語言一致性/效能/防竄改，抽 Rust crate 經 **UniFFI** 產生 Kotlin/Swift 綁定，Android+iOS+JVM 共用同一核心；KMP 層只做 API 與平台整合。觸發條件：KMP 加密函式庫成熟度不足、三平台行為一致性測試成本過高、或需 ESP32/嵌入式共用核心。
- **PoC Python 對照遷移路徑**：Python PoC 模組為規格與測試向量來源（common/peer/server_group/camouflage/cover_traffic/init_brokers）；遷移順序 core 狀態機與加密向量先行（以 PoC unit 148+server_group 51 為對照測試集，逐項移植為 KMP commonTest），再 server/client facade，最後 demo apps 改 KMP 範例；Python 版保留為對照實作與 e2e 驅動，直到 KMP 版全外部流程 13/13 等效通過。
- 同步節奏：Phase 1 plugin 介面、Phase 2 API、Phase 4 SDK 三者以同一份介面契約（訂單狀態、錯誤碼、事件）對齊，任一變更三邊同步更新文件與測試。

---

## 8. 完整流程缺失審查（2026-12-24，v0.3）

全文見 [flow-gap-audit.md](flow-gap-audit.md)。分級：P0=12/28 前必補、P1=上線前、P2=之後。

P0 彙總：KMP CI 轉綠+jar 驗證、Ktor engine 向量差異表、executor 不自動 redirect 與 timeout 由 deadline 推導、加工 key 模型定版（賣家資產、平台不持有）與加工失敗 fallback 拍板（建議 502）、錯誤碼目錄、版本相容矩陣、envelope 版本語意、媒合指標記錄、demo 數字標示、KV 統一 pair array、presence/試連 demo 邊界標明。

P1 重點：真試連+定期複檢、seat 原子扣減、session 續期/排空、大 payload 分塊、加工 key 輪替/外洩處置、DNS rebinding、帳本稽核與爭議收據 schema、宿主錢包補償、風控連動、合規文件。

現況更新（v0.2 後）：plugin demo 接 Workers+D1 真後端並美化上線；gateway 第一代公開 init 定版；SDK KMP 盲寫+CI 盲修；怪異 HTTP 390 筆與雙層加密回應鏈路 538 筆全過，Kotlin 向量同步 CI 驗證。
