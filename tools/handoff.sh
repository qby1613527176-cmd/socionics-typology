#!/usr/bin/env bash
# handoff.sh <卷标识> <最后完成单元NN> [输出目录]
# 生成会话交接单：自动填 版本/commit/已完成单元/下一指针
set -euo pipefail
VOL="${1:?卷标识}"; LAST="${2:?最后完成单元如 08}"; SKILL_DIR="${SKILL_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"
OUT="${3:-${AUDIT_DIR:-$SKILL_DIR/../session-audit}}"
F="${DOC:-references/19-typing-workflow.md}"
VER=$(grep -m1 '^### SCS 判型工作流' "$F" | sed -E 's/.*(v[0-9.]+).*/\1/')
COMMIT=$(git -C "$(dirname "$F")/.." rev-parse --short HEAD 2>/dev/null || echo unknown)
NEXT=$((10#$LAST + 1)); NEXT=$(printf '%02d' "$NEXT")
ADDR=$(grep -m1 "^| 地址 | 单元 $NEXT" "$F")
NS=$(echo "$ADDR" | sed -E 's/.*本单元 L([0-9]+).*/\1/')
NE=$(echo "$ADDR" | sed -E 's/.*本单元 L[0-9]+–L([0-9]+).*/\1/')
NEXTNAME=$(grep -m1 "^# $NEXT\. " "$F" | sed -E "s/^# $NEXT\. //")
mkdir -p "$OUT"
MD="$OUT/${VOL}-HANDOFF-${VER}.md"
{
echo "# 交接单 · ${VOL} · ${VER}"
echo
echo "- 生成：$(date '+%Y-%m-%d %H:%M')｜版本：$VER｜commit：$COMMIT"
echo
echo "## 1. 版本"
echo "- 流程文档：$VER ($COMMIT)"
echo
echo "## 2. 卷与材料"
echo "- 卷标识：$VOL"
echo "- 材料：待填（已提供/未提供）｜信道：待填（问卷/长期文字/语音/视频）"
echo
echo "## 3. 已完成单元"
for d in "$OUT"/SIMRUN-*"$VOL"* "$OUT"/*"$VOL"-*; do :; done
shopt -s nullglob
for f in "$OUT"/*.md; do
  b=$(basename "$f")
  case "$b" in *HANDOFF*) continue;; esac
  n=$(echo "$b" | sed -E 's/^[^0-9]*([0-9]{2}).*/\1/')
  if [ -n "$n" ] && [ "$((10#$n))" -le "$((10#$LAST))" ]; then echo "- $n｜$b"; fi
done | sort -u
echo
echo "## 4. 当前位置"
echo "- 已完成至单元 $LAST"
echo
echo "## 5. 指针（下一单元）"
echo "- 单元：$NEXT／$NEXTNAME"
echo "- 行段：L$NS–L$NE"
echo "- 命令：\`sed -n '${NS},${NE}p' $F\`"
echo "- 必读：见下一单元契约②"
echo
echo "## 6. 未决项"
echo "- 待裁决 A/B/C：无"
echo "- 待复核：无"
echo "- 未闭合口径：见 §15.3 硬阻断清单"
echo
echo "## 7. DRILL 清单"
echo "- 待填：演练单元 NN 列表（材料到达后从最近 DRILL 重做）"
echo
echo "## 8. 关键决策"
echo "- 待填：已拍板口径（防止新会话重争）"
echo
echo "## 9. 新会话进入步骤（§三十九·十-三）"
echo "1) 全读理论层 88 文件＋完整流程文档（≈700K）；2) 读本单＋各阶段 MD；3) 四校验（版本/指针/单元状态/材料）；4) 从指针处继续。"
} > "$MD"
echo "已生成：$MD"
