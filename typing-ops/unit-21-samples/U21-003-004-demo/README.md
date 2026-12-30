# U21-003/004 虚构案例 C-DEMO-001（S0–S7 闭环演练）

> 全部虚构（C-DEMO-001 / H1 / H2）；**不是真实案例/真实答卷**，不用于类型判断、不进入判型证据链；qbank P3 不作判型验证。Freeze Packet Schema **1.1**（Options 展示顺序冻结；S5 `Status=frozen_pending_issue`；S6 独立 issuance）。

## 目录

| 文件 | 说明 |
|---|---|
| `freeze-packet.json` | 权威 Freeze Packet（v1.1；hash `f791f7…5511`） |
| `qbank-index-demo.json` / `qbank-index-match.json` | 虚构题库检索索引（无合格/有合格现有题） |
| `responses-noexperience.tsv` | 全 NO_EXPERIENCE → `R2_UNRESOLVED`（不判无效） |
| `r1-snapshot.txt` | 虚构 R1 快照；哈希与 packet 的 `R1-Snapshot-SHA256` 一致 |
| `semantic-review.json` | 独立语义复核记录（虚构复核者；`Disposition=PASS`；六项 Checks；REVISE 会被 `issue` 阻断） |
| `responses-all-statuses.tsv` | 八种 `Answer-status` 的虚构回收数据（含 DUPLICATE/不适用 Event-ID/无经历等） |
| `responses-unresolved.tsv` | 混合/部分回答 → `R2_UNRESOLVED` |
| `responses-invalid.tsv` | 全拒答/无经历/无回答/无效 → `R2_INVALID` |
| `responses.tsv` | 默认成功路径（同 all-statuses） |
| `generated/` | 实际运行产物：`retrieval-log.json`、`respondent-questionnaire.md`、`response-template.tsv`、`issuance.json`、`r2-diff.tsv`、`closure.json`、`verify-report.json` |
| `RUN-LOG.txt` | 真实命令与输出记录 |

## 复跑

```bash
python3 typing-ops/unit-21-runtime/u21.py verify-case \
  typing-ops/unit-21-samples/U21-003-004-demo/C-DEMO-001
```

- 成功路径：`S0_OK` → `retrieve`（无合格现有题→GENERATE_NEW）→ S5 校验/渲染 → S6 `ISSUED_PAUSED`/案例 `WAITING_ANSWER`（独立语义复核 PASS；issuance 绑定 `Respondent-View-SHA256`）→ S7 `R2_CLOSED`/案例 `CLOSED`；`A=1,B=0,Usable=3,Rows=8,Duplicate=1`；R1/Freeze 未变。
- 负例由 `typing-ops/unit-21-runtime/test_u21.py` 覆盖（36 项：不触发/Gate/缺字段/预测相同/全部硬淘汰/旧哈希/重选/非盲缺失/语义 REVISE/选项重排/响应交叉/DUPLICATE/发卷后改包；以及 NO_EXPERIENCE→R2_UNRESOLVED、第二个关键 Need 未决不闭合、零回答等待/过期、篡改发卷视图阻断、qbank 检索优先三情形等）。
- 边界：本样例证明机器可复算与流程走通；不证明真实语义效度；不把演示输出当真实发卷或真实判型。
