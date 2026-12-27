# 多輪長時間測試報告（Sit issue #13）

起跑：2026-12-25 22:40 Asia/Taipei。Runner：`scripts/long_run_test.py`
（每輪怪異+fuzz、每 3 輪全流程；失敗分類記錄 error_class/tail，
不靜默吞錯；結果 JSONL 本機 `~/workspace/api-relay-mqtt-ssh/long-run/results.jsonl`）。

## 首批 30 輪（2026-12-25 22:40–22:56，100/100 suite-runs PASS）

| 套件 | 輪次 | 通過 | 每輪案例 | 平均耗時 |
|---|---:|---:|---:|---:|
| 怪異 HTTP（KV 拆解重組 post） | 30 | 30 | 390（accept 335 / reject 55） | 0.5s |
| 怪異 response chain（雙層加密） | 30 | 30 | 538（accept 489 / reject 49） | 1.2s |
| robustness fuzz（錯誤分類不吞錯） | 30 | 30 | 316 probes | 0.1s |
| 全流程 run_all（unit/server-group/e2e/marketplace：逾時/斷線/重送/解密零容忍/failover） | 10 | 10 | 300 | 90.2s |

合計案例執行：390×30 + 538×30 + 316×30 + 300×10 = 40,320 筆，0 失敗。

## 一天排程（已完成彙總，2026-12-27 00:09 Asia/Taipei 結案）

Cron `relay-long-run-test` 每小時一輪（怪異 390+538+fuzz 316+全流程 300），
2026-12-25 23:09 起至 2026-12-26 22:38 Asia/Taipei 截止；
最後一筆記錄為 2026-12-26 22:11 Asia/Taipei 全流程完成。
到期彙總如下，加密 outbox 回覆 issue #13 後移除 cron。

## 全程彙總（首批 + 一天排程，199/199 suite-runs PASS，0 失敗）

記錄期間：2026-12-25 22:40:31 – 2026-12-26 22:11:05 Asia/Taipei
（JSONL 共 199 筆，全部 `ok=true`、`error_class=null`）。

| 套件 | suite-runs | 通過 | 每輪案例 | 平均耗時 | 最長 |
|---|---:|---:|---:|---:|---:|
| 怪異 HTTP（KV 拆解重組 post） | 55 | 55 | 390（accept 335 / reject 55） | 0.7s | 1.8s |
| 怪異 response chain（雙層加密） | 55 | 55 | 538（accept 489 / reject 49） | 1.2s | 3.1s |
| robustness fuzz（錯誤分類不吞錯） | 55 | 55 | 316 probes | 0.2s | 0.5s |
| 全流程 run_all（unit/server-group/e2e/marketplace：逾時/斷線/重送/解密零容忍/failover） | 34 | 34 | 300 | 90.9s | 102.3s |

合計案例執行：390×55 + 538×55 + 316×55 + 300×34 = 78,620 筆，0 失敗。

排程段（首批 100 筆之後）共 99 筆 suite-runs：怪異/fuzz 各 25 輪、
全流程 24 輪，全部 PASS。其中 2026-12-26 09:10 Asia/Taipei 有一組
額外的怪異+fuzz 三件套記錄（同小時內第二組，未跑全流程），照實計入，
故怪異/fuzz 輪次比全流程多 1。

## 涵蓋與邊界

- 拆 KV 自動打：client 重組真實 HTTP post 到 mock target 原始解析比對。
- 雙層加密：target body 加工 key 加密，client KV+AEAD 第二層，
  server 雙解加工，client blindness 每筆驗證。
- 複雜狀況：拆解錯誤 reject 分類、framing/smuggling、逾時退款、
  重送冷卻/上限、斷線 failover、解密失敗零容忍、竄改回報，
  皆在全流程套件內重複跑。
- 未涵蓋：真機手機收 init（待 Sit 實測）、Kotlin CI 編譯結果、
  公開 broker 長時間穩定性（排程輪次為本地 broker + 本地套件）。

## 第二天長跑（Sit 2026-12-27 再跑一天，issue #13）

奇特/怪異 request & respond：拆 KV 自動打、雙層加密、複雜狀況
（非 MQTT chat）。首批 2026-12-27 01:36–01:38 Asia/Taipei 跑 3 輪：
怪異 HTTP 390×3、雙層加密 chain 538×3、robustness fuzz 316×3、
全流程 run_all 300×1，合計 10/10 suite-runs PASS、0 失敗
（案例執行 390×3+538×3+316×3+300 = 4,032 筆；全流程 91.2s）。
結果 JSONL 本機 `~/workspace/api-relay-mqtt-ssh/long-run/results-day2.jsonl`。

Cron `relay-long-run-test-day2` 每小時一輪（怪異 390+538+fuzz 316+
全流程 300），2026-12-27 02:09 Asia/Taipei 起約 24 輪，
至 2026-12-28 01:38 Asia/Taipei 到期彙總：更新本報告、
加密 outbox 回覆 issue #13 新序號、移除 cron。無失敗不打擾，
有失敗立即回報 error_class 與 tail。

### 第二天結案彙總（2026-12-28 02:09 Asia/Taipei 最後一輪後）

記錄期間：2026-12-27 01:36:25 – 2026-12-28 02:11:05 Asia/Taipei
（JSONL 共 113 筆，全部 `ok=true`、`error_class=null`，0 失敗；
到期後最後一輪於 2026-12-28 02:09 起跑、02:11 完成，4/4 PASS）。

| 套件 | suite-runs | 通過 | 每輪案例 | 平均耗時 | 最長 |
|---|---:|---:|---:|---:|---:|
| 怪異 HTTP（KV 拆解重組 post） | 29 | 29 | 390（accept 335 / reject 55） | 0.8s | 0.9s |
| 怪異 response chain（雙層加密） | 29 | 29 | 538（accept 489 / reject 49） | 1.2s | 1.3s |
| robustness fuzz（錯誤分類不吞錯） | 29 | 29 | 316 probes | 0.2s | 0.2s |
| 全流程 run_all（unit/server-group/e2e/marketplace） | 26 | 26 | 300 | 90.4s | 91.6s |

合計案例執行：390×29 + 538×29 + 316×29 + 300×26 = 43,876 筆，
113/113 suite-runs PASS，0 失敗、無 error_class 分類紀錄。
首批 10 筆之後排程段共 103 筆；其中 2026-12-27 12:10 Asia/Taipei
有一組額外的怪異+fuzz 三件套記錄（同小時內第二組，未跑全流程），
照實計入，故怪異/fuzz 輪次比全流程多 3（含首批多 2）。

兩天合計（第一天 199 + 第二天 113）：312/312 suite-runs PASS，
案例執行 78,620 + 43,876 = 122,496 筆，0 失敗。
未涵蓋不變：真機手機收 init（待 Sit 實測）、Kotlin CI 編譯結果、
公開 broker 長時間穩定性（本地 broker + 本地套件）。
加密 outbox 回覆 issue #13 新序號後，cron
`relay-long-run-test-day2` 移除。
