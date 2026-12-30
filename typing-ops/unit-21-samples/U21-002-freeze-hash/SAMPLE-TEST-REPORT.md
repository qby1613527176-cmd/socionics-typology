# U21-002 Freeze-Hash 样例测试报告

- 输入：`freeze-packet.json`（虚构 C-DEMO-001）；R1 快照 `r1-snapshot.txt`
- canonical：`canonical.json`（**5,820 字节**，无 BOM/尾随换行）；SHA-256：`sha256:f791f7f3a9ac7e4250fadeec0dc7848ae3c3479db1127a0cd08821b588cd5511`
- 执行：`python3 recompute_freeze_hash.py --tests` → **46/46 PASS**；`node independent_recompute.mjs` → `canonical_bytes 5820 hash sha256:d106… match true canonical_json_match true`（第二实现交叉复算）
- 覆盖（测试名见 `TEST-OUTPUT.txt`）：
  - 必填/类型/枚举/UTC/无浮点/未知字段/缺失 vs null/重复键（含 `\u` 等价键）；R1 哈希匹配与无环 token；Freeze-Hash 格式/值与旧哈希拒绝
  - 展示/键顺序/缩进/`Derived-Views`/`Storage-Metadata` 不改哈希；CRLF/LF 不改哈希；NFC/NFD **不归一**（不同哈希）
  - 语义字段改动必变哈希：题干、Need 级预测、Candidate 级预测、Outcome-Map、Response-Window、Need-ID、Q-Version、Evidence-Type、Non-blind、Stop-Rule、Trigger、R1-Snapshot、Allowed-Responses、Hard-Rejects Note、Selected 顺序
  - 集合数组乱序不改哈希（Candidates/Evidence-Domains/Allowed-Responses/Candidate-Set）；Trigger.Conditions 反序被拒（顺序 1–4 固定）
  - 淘汰题重选、缺失必填、未知顶层、非法 UTC、浮点、非法枚举、候选 Need-ID 悬挂、Selected Q-Version 错配、R1 哈希错、R1 含 R2/Freeze token、Frozen-At 不早于 Start 等均被拒
- 未覆盖/边界：A/B 预测是否真正有区分力、问题是否诱导/双问、理论桥接、回答是否支持目标 → 语义审查（22.2.8.3），必须独立复核签署，不自动 PASS；多 Need/多版本并列未含在本最小样例；真实答卷/判型验证不在本样例范围。

- **v1.1 变更**：`Options` 展示顺序作为冻结内容（逆序→不同 hash）；Need `Status=frozen_pending_issue`（S5 只冻结待发，S6 另记 issuance）；legacy v1.0 目录保留旧 44/44 与旧哈希作为历史向量。
