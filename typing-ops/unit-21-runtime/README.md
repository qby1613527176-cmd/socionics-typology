# 22.2 自动化运行工具（v7.17.7 / 原 21.6）

> 只读/确定性校验与状态编排；**不做类型判定、不做真实发卷、不替代独立语义复核**。所有样例为虚构 `C-DEMO-001`，不是判型验证；qbank/P3 只按需参考，不入本工具证据链。

## 文件

| 文件 | 作用 |
|---|---|
| `u21.py` | 执行入口（复用 `U21-002-freeze-hash/recompute_freeze_hash.py` 的 canonical/validate） |
| `response-template.tsv` | U21-004 空白回收登记表（表头 9 列） |
| `response-schema.json` | 机器可读字段/枚举/状态组合/闭合规则 |
| `TEST-OUTPUT.txt` | 运行时测试日志（36/36 PASS） |
| `test_u21.py` | 自动化测试（正例+负例） |

## 命令（`python3 typing-ops/unit-21-runtime/u21.py ...`）

| 命令 | 作用 | 典型退出码 |
|---|---|---|
| `precheck <packet> [--r1 <file>]` | S0 触发四条件+Gate+上游；不触发打印 `NO_QUESTION` | 0=通过；10=不触发；2=schema错 |
| `validate <packet> --r1 <file>` | S1–S5：schema/引用/哈希/R1 快照/Options 顺序 | 0=VALID；1=阻塞 |
| `select <packet>` | S4：全部候选被硬淘汰且 Selected 空 → 合法 `NO_QUESTION` | 0；1=非法 |
| `render <packet> --r1 <file> --outdir <dir>` | S5：生成 `respondent-questionnaire.md`、`response-template.tsv`、`s5-report.json` | 0；1=阻塞 |
| `issue <packet> --r1 <file> --semantic-review <sr.json> --outdir <dir> --issued-at <UTC>` | S6：校验独立语义复核 PASS 后写 `issuance.json`（`ISSUED_PAUSED`）；拒绝覆盖 | 0；1=阻塞 |
| `respond <packet> --r1 <file> --issuance <json> --responses <tsv> --outdir <dir>` | S7：校验回收交叉约束/去重，写 `r2-diff.tsv`、`closure.json`（`R2_CLOSED/R2_UNRESOLVED/R2_INVALID`） | 0=处理成功；1=非法/冻结被改 |
| `verify-case <case_dir> [--outdir <dir>]` | S0/S5/S6/S7 串联并核对 R1/Freeze 未变，写 `verify-report.json` | 0=通过；1=阻塞 |

`issue` 必须提供独立语义复核记录（`Semantic-Review-Schema-Version=1.0`、`Independent=true`、`Disposition=PASS`、六项 `Checks` 均为 PASS、`Reviewed-Freeze-Hash` 等于当前 packet hash、`Signed-At` UTC ≥ `Frozen-At`）。模型只能出建议；无独立签署或 `REVISE/NEEDS-ADJUDICATION` 不得发卷。S6 只写 issuance，不改 Freeze Packet；issuance 绑定 `Respondent-View-SHA256`（重新生成并校验视图）、`External-Delivery-Status`（`NOT_VERIFIED`/`VERIFIED`；未核实外部送达不得称已验证）、`Semantic-Review-SHA256`、`Case-Lifecycle-State=WAITING_ANSWER`；S7 检查 `Freeze-Hash`/R1/视图未变。

## U21-004 字段字典（9 列）

`Response-ID`（唯一，`RSP-*`）｜`Question-ID`（必须来自冻结 Selected）｜`Event-ID`（`EV-*`；无真实事件=`N/A`）｜`Observation-type`（`real_past_event/current_observable_behavior/hypothetical/self_evaluation/no_experience/not_applicable`）｜`Answer-status`（八态）｜`Target-outcome`（`A-Support/B-Support/Mixed/Other/No-Experience/Unable`）｜`Evidence-use`（`supporting/non_supporting/partial_only/duplicate_not_counted/none`）｜`Original-Response-ID`（仅 DUPLICATE）｜`notes`。
完整合法组合见 19 号 22.2.8.5 与 `response-schema.json`。要点：仅 `supporting` 计支持；`NO_EXPERIENCE`→`No-Experience`；`REFUSED/NO_RESPONSE/INVALID`→`Unable` 且 `not_applicable`/`N/A`/`none`；`DUPLICATE` 复用原 Event-ID/题目/结果并引用原记录，不重复计；`Event-ID` 不用空字符串/不用伪造事件。

## 夹具与复跑

```bash
python3 typing-ops/unit-21-runtime/test_u21.py
python3 typing-ops/unit-21-runtime/u21.py verify-case \
  typing-ops/unit-21-samples/U21-003-004-demo/C-DEMO-001
```

样例 `typing-ops/unit-21-samples/U21-003-004-demo/C-DEMO-001/`：`freeze-packet.json`（Schema 1.1）、`r1-snapshot.txt`、`semantic-review.json`（虚构独立签署）、`responses-all-statuses.tsv`（八态）、`responses-unresolved.tsv`、`responses-invalid.tsv`、`responses.tsv`；`generated/` 为实际运行产物（问卷、回收表、issuance、r2-diff、closure、verify-report）。

**逐 Need 闭合**：每个冻结 Need-ID 都是关键 Need；仅所有 Need 均 RESOLVED 才 `R2_CLOSED`；NO_EXPERIENCE/REFUSED/NO_RESPONSE 等为有效但不足→`R2_UNRESOLVED`，不判 `R2_INVALID`；`R2_INVALID` 仅全 INVALID/执行非法；零回答到期→`R2_UNRESOLVED`。

**边界**：`AUTO`（schema/hash/引用/组合/状态/逐Need）与 `SEMANTIC`（预测区分力/诱导/桥接/回答支持/独立性；须独立复核签署）分开报告；`PRIVACY`（全虚构、无 raw/真人/真实文件名）与 `LIFECYCLE`（S0–S7、五终态、失败不伪装成功）单独列；语义不因自动测试全绿自动 PASS。未覆盖：多 Need/多题复杂版本并发、真实发卷/真实答卷、真实类型判定。
