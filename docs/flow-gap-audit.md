# 完整流程缺失審查（flow-gap-audit）

> 2026-12-24 審查。對照 SPEC §18.6–§19、PRODUCTION-PLAN v0.2、plugin/api/gateway/SDK 現況、怪異 HTTP 測試（390 筆）與雙層加密回應鏈路（538 筆）發現。
> 分級：**P0 = 12/28 前必補**（demo/Phase 4 成果可信度）、**P1 = 上線前**（收真錢/真宿主前）、**P2 = 之後**。
> 原則：未決事項標待決，不預設答案；模組化、單一職責。

## 0. 已覆蓋（不重複列缺失）

- §18.6 媒合主流程、§18.7 錯誤處理、§18.8 逾時作廢退款回餘額、§18.9 動態密語+重送、§18.10–§18.12 備援 init 五項驗證+竄改回報、§18.15/§18.16 偽裝/cover（預設關）、§19 server 群組 failover/epoch fencing、解密零容忍。
- Plugin demo 接 Workers+D1 真後端；賣家上架三種輸入+格式正規化+試連狀態。
- KV pair array + body_b64、framing/Set-Cookie/非 latin-1 等拆解規則已定版並有 390+538 筆向量。

## 1. 媒合前（上架/呈現/購買）

| # | 缺失 | 分級 | 補強 |
|---|---|---|---|
| 1.1 | 賣家在線證明僅心跳，demo 後端為 mock 推進；真 SDK presence 未接 api | P0 | gateway presence 事件接 market-api，PRESENTED 以真心跳為準；離線自動下架時限寫入契約 |
| 1.2 | broker-real 試連 demo 為後端複檢非真連；憑證過期/被賣家撤銷的定期複檢無排程 | P0/P1 | P0 文件標明 demo 邊界；P1 gateway 真試連 + 定期複檢 + 失效自動下架通知賣家 |
| 1.3 | 上架審核：加工服務內容/目標 API 是否合法、賣家身分與收款身分綁定 | P1 | 上架審核清單 + 內容規範 + 下架流程（合規 §9） |
| 1.4 | 價格/效期/抽成未定版，demo 數字（1000/90-10）易被誤認正式 | P0 | UI 與文件標 demo 數字；Phase 0 決策後全邊同步 |
| 1.5 | 庫存/seat 併發：demo D1 無原子扣減壓力測試；同 seat 多訂單競態 | P1 | 冪等鍵 + 條件更新（WHERE stock>0）+ 競態測試 |
| 1.6 | 買家購買前預檢：SDK 版本/能力（payload/併發 tier）與商品規格不符 | P1 | 購買前 capability 檢查，不符擋下並中立錯誤碼 |

## 2. 媒合中（init/ack/交握/完成回報）

| # | 缺失 | 分級 | 補強 |
|---|---|---|---|
| 2.1 | 公開 init 第一代：無 ACL、握手逾時、retained 不可靠已文件化，但媒合成功率/逾時率無量測儀表 | P0 | gateway/API 記錄下單→SESSION_ACTIVE 時長、init 連線失敗率；升級自架門檻以數據觸發（plan §7.2） |
| 2.2 | 雙完成回報與 escrow 放款時點未定版（媒合完成 vs session 結束） | P1 | Phase 0 決策；狀態機兩分支皆保留測試 |
| 2.3 | 重送濫用：60s/3 次已有，跨訂單濫用、賣家故意拖延的信譽/保證金連動未接 | P1 | 重送紀錄進風控評分；保證金規則待決後連動 |
| 2.4 | 時鐘偏移 ±60s 已定，SDK/API/gateway 三邊實作一致性無對照測試 | P1 | 共用測試向量（過期/未來時間戳邊界） |
| 2.5 | 媒合訊息版本欄位與舊 SDK 相容：新欄位加入時舊版行為未定義 | P0 | envelope v 欄位語意定版：未知欄位忽略、必填缺失拒絕+回報；寫入 protocol 文件 |
| 2.6 | init 斷線計時暫停僅 unit，未做真斷線 e2e | P1 | gateway 斷線注入 e2e |

## 3. 媒合後（session/txn/結束）

| # | 缺失 | 分級 | 補強 |
|---|---|---|---|
| 3.1 | session 續期、idle/duration/max_txns 觸發未全測；到期時 in-flight txn 處置 | P1 | 續期流程 + 到期排空（拒新 txn、in-flight 完成或失敗不重打）測試 |
| 3.2 | 多 match/多 session 同 client 路由未做 | P2 | session 路由表設計，需求確認後排 |
| 3.3 | 大 payload 分塊（256KB 上限提案）與 streaming 未支援，超限錯誤碼未定 | P1 | 超限中立錯誤 + 分塊協定（seq/total/sha256）或明文不支援 |
| 3.4 | 斷線重連同 match 續用 vs 解密失敗必新 match 的邊界判定測試 | P1 | 情境矩陣測試（網路斷/程序重啟/解密失敗） |
| 3.5 | 結束後憑證撤銷在外部 broker（無 dynsec）不可即時踢除，殘留窗口量化未文件化 | P1 | 各供應商撤銷延遲表 + 短效憑證效期上限 |

## 4. 雙層加密與加工 key 管理

| # | 缺失 | 分級 | 補強 |
|---|---|---|---|
| 4.1 | 加工 key 來源未定：誰產生、如何交付 server、與 target 的約定（測試為假設 server 持有） | P0 | 文件定版模型：加工 key 屬賣家加工服務資產，平台不持有、不經 init 下發；交付走賣家自有通道 |
| 4.2 | 加工 key 輪替：版本欄位（scheme 已含 v1）、新舊並行窗口、舊 key 銷毀 | P1 | key_id 進加密 header、server 多 key 並行解、輪替流程與測試向量 |
| 4.3 | 加工 key 外洩處置：影響範圍（歷史密文）、通知、強制輪替、訂單凍結 | P1 | 事件處置手冊；與竄改回報/strike 連動 |
| 4.4 | 加工失敗（解不開/格式錯）fallback 未決（502 提案 vs 原始回應）；原始回應會洩密文形狀與加工存在 | P0 | 建議 502 中立錯誤，待 Sit 拍板；定版前 SDK 預設 502 |
| 4.5 | AD 綁定已含 scheme+status；txn/phase 綁定在加工層是否需要（防跨 txn 重放密文） | P1 | 加工 blob AD 加 txn_id 雜湊評估 + 重放測試 |
| 4.6 | json-mark 語意加工非 byte-identical 已知；加工操作目錄（add-header/json-mark/none）與買家預期揭露 | P1 | 商品頁揭露加工型態；byte-identical 需求標示 |

## 5. Ktor executor 邊界（client SDK 自動執行）

| # | 缺失 | 分級 | 補強 |
|---|---|---|---|
| 5.1 | Ktor engine 差異（CIO/OkHttp/Darwin）對怪異 header/重複 header/Set-Cookie 的保留行為未實測，盲寫中 | P0 | CI 以 538 向量驗 JVM；Android/iOS engine 各加向量測試，差異表文件化 |
| 5.2 | Redirect 政策：自動跟隨會改變 egress 語意與 header 洩漏；預設應不跟隨或限同 host | P0 | executor 定版：不自動 redirect，3xx 原樣 KV 回 server 決策 |
| 5.3 | DNS rebinding/私網目標：allowlist 已有，解析後 IP 檢查未做 | P1 | 解析後私網拒絕 + redirect 目標複檢 |
| 5.4 | Timeout 分層：連線/讀取/整體 txn deadline 對齊 envelope deadline_ms | P0 | executor timeout 由 deadline 推導，逾時中立錯誤進 process-response |
| 5.5 | 連線池/併發上限與 max_concurrent_txns 對齊、背壓 | P1 | 併發閘門 + 佇列上限，超限拒絕不無限排隊 |
| 5.6 | TLS 驗證：自簽 target、憑證釘選需求未定；預設系統信任 | P1 | 預設嚴格驗證；釘選為進階設定，文件警告 |
| 5.7 | Body 全緩衝記憶體上限與 256KB 提案對齊；超大回應截斷 vs 拒絕 | P1 | 上限拒絕 + 錯誤碼，不截斷造假 |

## 6. 錯誤/逾時/重送

| # | 缺失 | 分級 | 補強 |
|---|---|---|---|
| 6.1 | 錯誤碼目錄三邊（plugin/API/SDK）未統一對照表 | P0 | 中立錯誤碼表單一來源，文件+測試對照 |
| 6.2 | 非冪等 txn 重試禁止已有原則，client 執行後斷線的不確定狀態（打了沒回）處置 | P1 | txn 狀態 unknown 標記、對帳以收據為準、不自動重打 |
| 6.3 | HiveMQ resend 逾時根因未定（EMQX 通過） | P2 | 供應商差異紀錄保留；正式供應選型避開未解組合 |

## 7. 結算/爭議/帳本

| # | 缺失 | 分級 | 補強 |
|---|---|---|---|
| 7.1 | demo D1 帳本非複式、無對帳報表；餘額效期/提領未決 | P1 | 複式或等效稽核設計、每日對帳、提領規則 Phase 0 |
| 7.2 | 爭議證據：雙端 hash 收據已有設計，API/gateway/SDK 收據格式統一未定 | P1 | 收據 schema 定版 + 爭議凍結/裁決流程文件 |
| 7.3 | 部分完成結算（完成 txn 計費、未完成退款）比例規則 | P1 | 規則表 + 帳本測試案例 |
| 7.4 | 宿主錢包 callback 失敗/逾時的補償（扣了沒建單、建單沒扣） | P1 | 冪等鍵 + 對帳補償流程，plugin 介面文件補 |

## 8. 風控/觀測/版本相容/宿主整合

| # | 缺失 | 分級 | 補強 |
|---|---|---|---|
| 8.1 | 風控：新帳號限額、strike/竄改處置與真額度連動、異常媒合偵測 | P1 | 規則表 + 處置可實際凍結/限額 |
| 8.2 | 觀測：媒合成功率、逾時率、init 健康、竄改量、結算差異告警 | P0/P1 | P0 指標定義與記錄；P1 告警門檻與值班 |
| 8.3 | 版本相容矩陣：plugin/API/SDK/envelope 四邊版本與棄用政策 | P0 | 相容矩陣文件 + CI 向量守門 |
| 8.4 | 宿主整合：token 驗證方式（宿主簽發格式）、主題/語系、事件契約測試 | P1 | 宿主整合契約測試範例（demo 宿主即範本） |
| 8.5 | KMP CI 未轉綠前 Phase 4 產物（jar/AAR/XCFramework）未證實 | P0 | CI 綠 + artifact 驗證為 12/28 門檻 |
| 8.6 | vendored 副本與三種 KV 格式並存（dict/pair array/物件）統一 follow-up | P0 | 主流程統一 pair array；vendored 改套件依賴 P1 |

## 9. 合規

| # | 缺失 | 分級 | 補強 |
|---|---|---|---|
| 9.1 | 匿名邊界、資金持有主體、稅務/付款實名、內容規範與下架 | P1 | 合規文件經 Sit 確認後才收真錢 |
| 9.2 | 座位擁有者知情同意（連線 metadata 可見）、買賣家隱私揭露 | P1 | 上架/購買同意文案 |
| 9.3 | log 保留與個資：平台只存 hash 收據原則的落實檢查 | P1 | log 掃描守門（body/token 不入 log）CI 檢查 |
| 9.4 | 授權模式未決（proprietary 佔位） | P1 | Sit 決策 |

## 10. 12/28 前必補清單（P0 彙總）

1. KMP CI 轉綠 + jar artifact 驗證（8.5）；Android/iOS engine 向量差異表（5.1）。
2. Ktor executor 定版：不自動 redirect、timeout 由 deadline 推導（5.2/5.4）。
3. 加工 key 模型文件定版 + 加工失敗 fallback 拍板（4.1/4.4）。
4. 錯誤碼目錄 + 版本相容矩陣 + envelope 版本語意（6.1/8.3/2.5）。
5. 媒合指標記錄（成功率/逾時/時長）與 demo 數字標示（2.1/1.4/8.2）。
6. KV 格式統一 pair array follow-up 排程（8.6）；presence 真接或標明 demo 邊界（1.1/1.2）。
