# U21-002 Freeze-Hash 规范化验证样例（v1.0 历史向量；虚构；非真实案例）

> 目的：验证 19 号文档 21.6.2A 的 Freeze-Hash 规范可复算，以及“展示变更不改变哈希、语义字段变更必然改变哈希、旧哈希不可复用”。
> 全部内容虚构（`C-DEMO-001`/`H1`/`H2`），不含真实答卷/真人/判型结论；不能作为类型判断材料。

## 文件

| 文件 | 角色 |
|---|---|
| `freeze-packet.json` | 唯一权威 Freeze Packet（含 `Freeze-Hash`；顶层必填） |
| `r1-snapshot.txt` | 虚构 R1 快照；`R1-Snapshot-SHA256` = 此文件**原始字节**的 SHA-256 |
| `canonical.json` | 规范化字节（UTF-8；无空白、键/数组规范化；不含 `Freeze-Hash`） |
| `canonical.sha256` | canonical 字节的 SHA-256（与 `Freeze-Hash` 去前缀一致） |
| `recompute_freeze_hash.py` | 参考实现 + 结构校验 + 44 项测试（Python 标准库） |
| `independent_recompute.mjs` | 第二实现（Node 标准库；只做 canonical 字节/SHA-256 交叉复算，不做语义/全量校验） |
| `TEST-OUTPUT.txt` | 实际 44/44 测试输出 |
| `SAMPLE-TEST-REPORT.md` | 测试项、结果与未覆盖边界 |

## 复算

```bash
python3 typing-ops/unit-21-samples/U21-002-freeze-hash/recompute_freeze_hash.py
node typing-ops/unit-21-samples/U21-002-freeze-hash/independent_recompute.mjs
python3 typing-ops/unit-21-samples/U21-002-freeze-hash/recompute_freeze_hash.py --tests
```

- 当前 `Freeze-Hash`：`sha256:d10666f288c8e4493cb638dd8bdf79cc91ffaee90858f33d42cadf69059f0fbd`
- canonical 字节：5,813 字节；Python 参考实现与 Node 第二实现得到相同 SHA-256，并都与 `canonical.json` 字节及 `canonical.sha256` 一致。
- **边界**：本样例只证明 canonicalization/哈希/引用结构与列出的反例；不证明 A/B 预测真有区分力、问题不诱导或回答支持目标；语义审查仍按 21.6.8.3 留证并需独立复核，不自动 PASS。

## 规范化摘要（详见 21.6.2A）

删除 `Freeze-Hash`/`Derived-Views`/`Storage-Metadata` → 字符串仅 CRLF/CR→LF（不做 Unicode 归一/trim）→ 对象键按 Unicode 码点升序 → `Need-IDs`/`Candidates`/`Hard-Rejects` 按 ID 升序、`Evidence-Domains`/`Allowed-Responses`/`Candidate-Set` 按字符串升序、`Selected-Questions`/`Trigger.Conditions` 保序；`Options` 按 `Option-ID` 排序（v1.0 历史语义；样例 Options 为空） → 无空白 UTF-8 JSON（`ensure_ascii=False`）→ `sha256:<64 位小写 hex>`。参考实现严格解析重复键（含 `\u` 等价重复）并拒绝浮点、未知字段、缺失必填、非法 UTC/枚举。
