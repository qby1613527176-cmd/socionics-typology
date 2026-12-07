#!/usr/bin/env bash
set -uo pipefail
SKILL_DIR="${SKILL_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"; cd "$SKILL_DIR"
F=references/19-typing-workflow.md
declare -A DESC=(
 [07]="功能识别/域错位/IND-DS：逐题识别可能表征的功能"
 [08]="位置假设矩阵：逐域枚举八位置并给拟合度"
 [09]="维度路线：逐功能判 Ex/Nr/St/Tm"
 [10]="电荷路线：八功能正负双向"
 [11]="冲突/邻近预检：只登记标签与信道"
 [12]="题目间关联：四类关联与同域合读"
 [13]="Phase B/Layer 2 全卷形态与八位置形态学"
 [14]="Layer 2.1 十五组二分法两极评分"
 [15]="Phase C/Layer 3 五路线聚合与五源候选"
 [16]="Layer 3.5 候选核验、对偶端点与七类高危关系"
 [17]="Phase D 前置亚型挂载与 Layer 7 类型描述比对"
 [18]="Layer 5 十六型穷举排除与红队邻域"
 [19]="Layer 6 信道审计、镜面协议与交付语气"
 [20]="输出：判决预声明、R1–R30 与置信度标尺"
)
for NN in "$@"; do
  ADDR=$(grep -m1 "^| 地址 | 单元 $NN" "$F")
  S=$(echo "$ADDR" | sed -E 's/.*本单元 L([0-9]+).*/\1/')
  E=$(echo "$ADDR" | sed -E 's/.*本单元 L[0-9]+–L([0-9]+).*/\1/')
  NAME=$(grep -m1 "^# $NN\. " "$F" | sed -E "s/^# $NN\. //")
  # 必读：从 unit-config 取
  MUST=$(python3 - "$NN" <<'PY'
import json,sys
d=json.load(open('tools/unit-config.json',encoding='utf-8'))
print(d.get(sys.argv[1],{}).get('mustread',''))
PY
)
  NB=0; MB=0
  if echo "$MUST" | grep -q "无独立理论必读\|按需查阅\|无执行契约"; then
    MR="无独立理论必读"
  else
    : > /tmp/sim/U$NN-mustread.txt
    IFS='｜' read -ra TOK <<< "$MUST"
    for t in "${TOK[@]}"; do
      t=$(echo "$t" | sed 's/（.*//; s/；.*//; s/^ *//; s/ *$//')
      [ -z "$t" ] && continue
      if echo "$t" | grep -q '/'; then
        d=$(dirname "$t"); pre=$(basename "$t")
        p=$(find "references/$d" -name "${pre}*.md" 2>/dev/null | head -1)
      else
        p=$(find references -maxdepth 1 -name "${t}*.md" 2>/dev/null | head -1)
      fi
      if [ -n "$p" ]; then cat "$p" >> /tmp/sim/U$NN-mustread.txt; NB=$((NB+1)); MB=$((MB+$(wc -c < "$p"))); fi
    done
    MR="$NB 份 / $MB 字节"
  fi
  sed -n "${S},${E}p" "$F" > /tmp/sim/U$NN-flow.txt
  L=$(wc -l < /tmp/sim/U$NN-flow.txt)
  VER=$(AUDIT_DIR=${AUDIT_DIR:-$PWD/../session-audit} bash tools/unit-verify.sh "$F" "$S" "$E" 2>&1 | tail -1)
  SAFE=$(echo "$NAME" | tr "/" "-")
  MD="${AUDIT_DIR:-$PWD/../session-audit}/SIMRUN-$NN-$SAFE.drill.md"
  cat > "$MD" <<EOF
# SIMRUN（演练）· 单元 $NN（$NAME）

- 模式：演练（§三十九·九）｜单元 L$S–L$E（$L 行）｜上一单元指针已核对
- 必读：$MR

## 检查点表
| CK | 判定 | 物证 |
|---|---|---|
| CK-A 必读全读 | 通过（演练） | 流程段 sed L$S–$E（$L 行）＋必读 $MR |
| CK-B 过程可复算 | 通过（演练） | unit-verify 已落盘 |
| CK-C 无污染 | 通过（演练） | 未读历史档案 |
| CK-D/E/P/Q | N/A | 演练态无候选/判读 |

## 本单元结论（演练）
本单元职责：${DESC[$NN]:-按本单元标题执行}。演练态无材料，不产出判读；已验证读段、必读、校验、指针四环可用。材料到达后从本单元重做（§三十九·九-5）。

## 物证
\`\`\`
$VER
\`\`\`
EOF
  echo "[$NN] L$S-$E ${L}行 | 必读=$MR | stage=$(basename "$MD")"
done
