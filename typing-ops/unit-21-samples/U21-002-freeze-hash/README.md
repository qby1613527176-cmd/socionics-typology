# U21-002 Freeze-Hash 规范化验证样例（虚构；非真实案例）

> 目的：验证 19 号文档 22.2.2A 的 Freeze-Hash 规范可复算，以及“展示变更不改变哈希、语义字段变更必然改变哈希、旧哈希不可复用”。
> 全部内容虚构（`C-DEMO-001`/`H1`/`H2`），不含真实答卷/真人/判型结论；不能作为类型判断材料。

## 文件

| 文件 | 角色 |
|---|---|
| `freeze-packet.json` | 唯一权威 Freeze Packet（含 `Freeze-Hash`；顶层必填） |
| `r1-snapshot.txt` | 虚构 R1 快照；`R1-Snapshot-SHA256` = 此文件**原始字节**的 SHA-256 |
| `canonical.json` | 规范化字节（UTF-8；无空白、键/数组规范化；不含 `Freeze-Hash`） |
| `canonical.sha256` | canonical 字节的 SHA-256（与 `Freeze-Hash` 去前缀一致） |
| `recompute_freeze_hash.py` | 参考实现 + 结构校验 + 46 项测试（Python 标准库） |
| `independent_recompute.mjs` | 第二实现（Node 标准库；只做 canonical 字节/SHA-256 交叉复算，不做语义/全量校验） |
| `TEST-OUTPUT.txt` | 实际 46/46 测试输出 |
| `SAMPLE-TEST-REPORT.md` | 测试项、结果与未覆盖边界 |

## 复算

```bash
python3 typing-ops/unit-21-samples/U21-002-freeze-hash/recompute_freeze_hash.py
node typing-ops/unit-21-samples/U21-002-freeze-hash/independent_recompute.mjs
python3 typing-ops/unit-21-samples/U21-002-freeze-hash/recompute_freeze_hash.py --tests
```

- 当前 `Freeze-Hash`：`sha256:f791f7f3a9ac7e4250fadeec0dc7848ae3c3479db1127a0cd08821b588cd5511`
- canonical 字节：**5,820 字节**；Python 参考实现与 Node 第二实现得到相同 SHA-256，并都与 `canonical.json` 字节及 `canonical.sha256` 一致。
- **Schema 版本**：本目录为 **v1.1**（`Options` 展示顺序属于冻结内容；`Need.Status=frozen_pending_issue`，发卷事实由 S6 `issuance.json` 记录）。`legacy-v1.0/` 保留旧 v1.0 样例与 44/44 测试（旧哈希 `sha256:d10666f2…f0fbd`），不静默改变旧版含义。

**边界**：本样例只证明 canonicalization/哈希/引用结构与列出的反例；不证明 A/B 预测真有区分力、问题不诱导或回答支持目标；语义审查仍按 22.2.8.3 留证并需独立复核，不自动 PASS。

## 规范化摘要（详见 22.2.2A）

删除 `Freeze-Hash`/`Derived-Views`/`Storage-Metadata` → 字符串仅 CRLF/CR→LF（不做 Unicode 归一/trim）→ 对象键按 Unicode 码点升序 → `Need-IDs`/`Candidates`/`Hard-Rejects` 按 ID 升序、`Evidence-Domains`/`Allowed-Responses`/`Candidate-Set` 按字符串升序、`Selected-Questions`/`Trigger.Conditions`/`Options` 保序 → 无空白 UTF-8 JSON（`ensure_ascii=False`）→ `sha256:<64 位小写 hex>`。参考实现严格解析重复键（含 `\u` 等价重复）并拒绝浮点、未知字段、缺失必填、非法 UTC/枚举。
