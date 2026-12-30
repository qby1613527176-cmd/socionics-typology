#!/usr/bin/env bash
# selfcheck.sh [doc] — 发布/换会话前自检（§三十九·十一-5）
set -uo pipefail
SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
F="${1:-$SKILL_DIR/references/19-typing-workflow.md}"
FAIL=0
ok(){ echo "  ✔ $1"; }; bad(){ echo "  ✘ $1"; FAIL=$((FAIL+1)); }

echo "== 1) 版本三处一致 =="
V1=$(grep -m1 '^### SCS 判型工作流' "$F" | sed -E 's/.*(v[0-9]+\.[0-9]+\.[0-9]+|v[0-9]+\.[0-9]+).*/\1/')
V2=$(grep -m1 '当前生效版本为 \*\*' "$F" | sed -E 's/.*\*\*(v[0-9.]+).*/\1/')
V3=$(grep -m1 '^> \*\*版本：v' "$F" | sed -E 's/^> \*\*版本：(v[0-9.]+).*/\1/')
echo "  标题=$V1 生效=$V2 历史最新=$V3"
[ "$V1" = "$V2" ] && ok "标题=生效" || bad "标题≠生效"
[ "$V1" = "$V3" ] && ok "标题=历史" || bad "标题≠历史"

echo "== 2) 结构断言 =="
if bash "$SKILL_DIR/tools/gen-structure.sh" "$F" --check >/tmp/_sc.txt 2>&1; then ok "gen-structure --check 0 问题"; else bad "gen-structure --check 有问题"; sed -n '1,5p' /tmp/_sc.txt; fi

echo "== 3) 文档无绝对路径 =="
H=$(grep -cE '/(root|mnt|sdcard|Users)/' "$F")
[ "$H" -eq 0 ] && ok "无 /root /mnt /sdcard 路径" || bad "文档含绝对路径 $H 处"

echo "== 4) 20 单元契约五字段 =="
python3 - "$F" <<'PY'
import re,sys
L=open(sys.argv[1],encoding='utf-8').read().split('\n')
f=False;out=[];miss=[]
for l in L:
    if l.strip().startswith('```'): f=not f; out.append(True); continue
    out.append(f)
units=[(m.group(1),i+1) for i,l in enumerate(L) if not out[i] and (m:=re.match(r'^# (\d\d)\. ',l))]
for u,s in units:
    e=len(L)
    for j in range(s,len(L)):
        if not out[j] and L[j].startswith('# '): e=j; break
    seg='\n'.join(L[s-1:e])
    if u in ('21','22','23','24'): continue  # 工具/条件分支区，非执行单元
    need=['## %s.0 本单元契约'%u,'| 地址 |','| ① 重读流程段 |','| ② 完整读必读 |','| ③ 写盘 |','| ④ 出口 |']
    lack=[k for k in need if k not in seg]
    if lack: miss.append((u,lack))
print('  单元数:%d 缺项:%d'%(len(units),len(miss)))
for u,l in miss[:5]: print('   ✘ 单元%s 缺 %s'%(u,l))
sys.exit(1 if miss else 0)
PY
[ $? -eq 0 ] && ok "20 单元契约齐" || bad "契约缺项"

echo "== 5) 脚本无硬编码绝对路径 =="
P=$(grep -cE "'/root/|/mnt/|/sdcard/" $(ls "$SKILL_DIR"/tools/*.sh | grep -v selfcheck.sh) 2>/dev/null | awk -F: '{s+=$2} END{print s+0}')
[ "${P:-0}" -eq 0 ] && ok "tools/*.sh 无硬编码路径" || bad "脚本含硬编码路径 ${P} 处"

echo "== 6) 每单元内联指令（读段/写盘）=="
if python3 "$SKILL_DIR/tools/check-inline.py" "$F"; then ok "每单元含读段+写盘内联指令"; else bad "内联指令缺失"; fi

echo
[ "$FAIL" -eq 0 ] && echo "RESULT: PASS（§三十九·十一-5 六项全过）" || echo "RESULT: FAIL（$FAIL 项）"
exit $([ "$FAIL" -eq 0 ] && echo 0 || echo 1)
