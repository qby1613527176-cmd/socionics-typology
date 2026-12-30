#!/usr/bin/env bash
# gen-structure.sh <doc> [--check]
# 唯一真源=标题：重算单元行段并回填 契约/出口指针，重生成 §31 总表与 §34 覆盖表。
# --check 只校验不写（退出码非0=有问题）
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DSH_UNIT_CONFIG="${DSH_UNIT_CONFIG:-$SCRIPT_DIR/unit-config.json}"
DOC="${1:-references/19-typing-workflow.md}"
MODE="${2:-write}"
python3 - "$DOC" "$MODE" <<'PY'
import re,sys,json,os
doc,mode=sys.argv[1],sys.argv[2]
L=open(doc,encoding='utf-8').read().split('\n')
def flags(ls):
    o=[];f=False
    for l in ls:
        if l.strip().startswith('```'): f=not f;o.append(True);continue
        o.append(f)
    return o
F=flags(L)
units=[(m.group(1),i+1) for i,l in enumerate(L) if not F[i] for m in [re.match(r'^# (\d\d)\. ',l)] if m]
if not units: print('ERR: 未找到 "# NN. " 单元标题'); sys.exit(2)
R={}
for k,(u,s) in enumerate(units):
    e=len(L)
    for j in range(s,len(L)):
        if not F[j] and L[j].startswith('# '): e=j;break
    # 行段口径：末行＝下一标题前最后一个非空行（不含单元间空行）
    while e-2 >= s-1 and L[e-2].strip()=='':
        e-=1
    R[u]=(s,e)
order=[u for u,_ in units]
names={u:re.sub(r'^# \d\d\. ','',L[s-1]).strip() for u,s in units}
cfg={}
cfgpath=os.environ.get('DSH_UNIT_CONFIG','')
if not cfgpath or not os.path.exists(cfgpath):
    cand=os.path.join(os.path.dirname(doc),'unit-config.json')
    cfgpath=cand if os.path.exists(cand) else ''
if cfgpath and os.path.exists(cfgpath): cfg=json.load(open(cfgpath,encoding='utf-8'))
print('config:',cfgpath or 'MISSING','keys:',len(cfg))
D=r'[-\u2013\u2014]'
errs=[]
for u,s in units:
    if u in ('21','22','23','24'): continue   # 工具区/条件分支：非执行，豁免执行契约
    e=R[u][1]-1
    seg='\n'.join(L[s-1:R[u][1]])
    m=re.search(r'本单元 L(\d+)'+D+r'L(\d+)',seg)
    if not m or (int(m.group(1)),int(m.group(2)))!=(s,e):
        errs.append('单元%s 契约地址≠实测 L%d–L%d'%(u,s,e))
# 指针链
for k,(u,s) in enumerate(units):
    if u in ('21','22','23','24'): continue   # 工具区/条件分支不入主指针链
    if k+1>=len(units): break
    nx=order[k+1]; ns,ne=R[nx][0],R[nx][1]-1
    seg='\n'.join(L[s-1:R[u][1]])
    m=re.search(r'行段 L(\d+)'+D+r'L(\d+)',seg)
    if m and (int(m.group(1)),int(m.group(2)))!=(ns,ne):
        errs.append('单元%s 出口行段≠下一单元实测'%u)
print('单元数:%d | 契约/指针问题:%d'%(len(units),len(errs)))
for e in errs[:10]: print('  ✗',e)
if mode=='--check':
    sys.exit(1 if errs else 0)
# ---- 写回：契约/出口数字（幂等）----
for k,(u,s) in enumerate(units):
    if u in ('21','22','23','24'): continue
    e=R[u][1]-1
    nx=order[k+1] if k+1<len(order) else None
    ns,ne=(R[nx][0],R[nx][1]-1) if nx else (0,0)
    nname=names[nx] if nx else '链尾'
    mr=cfg.get(u,{}).get('mustread','').replace('{S}',str(s)).replace('{E}',str(e))
    nmr=cfg.get(nx,{}).get('mustread','').replace('{S}',str(ns)).replace('{E}',str(ne)) if nx else '—'
    for i in range(s-1,R[u][1]):
        l=L[i]
        if l.startswith('> **本步指令**（读段）') or l.startswith('> **本步指令**（单元读段·R0.2-g）'):
            l="> **本步指令**（读段）：执行 `sed -n '%d,%dp' references/19-typing-workflow.md`（本单元全段）；物证＝命令回显首末行。命令由生成器维护，勿手改行号。"%(s,e)
        elif l.startswith('> **本步指令**（写盘＋校验）'):
            l="> **本步指令**（写盘＋校验）：先写 `<工作区>/session-audit/<卷>-%s-<单元名>.md`（五件套＋物证），再执行 `bash tools/unit-verify.sh references/19-typing-workflow.md %d %d`；无输出＝伪重读。"%(u,s,e)
        if l.startswith('| 地址 |'):
            l=re.sub(r'本单元 L\d+'+D+r'L\d+','本单元 L%d–L%d'%(s,e),l)
            l=re.sub(r'下一单元 \d\d/[^｜]*','下一单元 %s/%s'%(nx,nname) if nx else '下一单元 链尾',l)
        elif l.startswith('| ① 重读流程段 |'):
            l=re.sub(r"sed -n '\d+,\d+p'","sed -n '%d,%dp'"%(s,e),l)
        elif l.startswith('| ② 完整读必读 |'):
            l='| ② 完整读必读 | %s |'%mr
        elif '⑤【下一步】必含四项' in l:
            l=re.sub(r'单元 \d\d/[^｜]*｜行段 L\d+'+D+r'L\d+｜命令 `sed -n \'\d+,\d+p\'',
                     "单元 %s/%s｜行段 L%d–L%d｜命令 `sed -n '%d,%dp'"%(nx,nname,ns,ne,ns,ne),l)
            if nx in ('21','22','23','24'):
                l='- **⑤【下一步】必含四项（缺一即单元未完成）**：**主执行链终点＝单元 20**；可选查阅工具区 21（21.0–21.5，独立探针/回测）与条件分支 22–24（22 R1全局复核/23 问卷设计发放/24 回收R2；仅 20.8A 条件满足时进入、不入常规链；**非执行单元、无契约/五件套/unit-verify**）｜不写行段命令｜必读 按需查阅；本区无执行契约'
            elif '｜必读 ' in l and nx and nmr:
                head=l.split('｜必读 ',1)[0]
                l=head+'｜必读 '+nmr
        L[i]=l
# §31
try:
    a=next(i for i,l in enumerate(L) if l.startswith('### 三十一·一'))
    b=next(i for i,l in enumerate(L) if l.startswith('### 三十一·二'))
    rows=['### 三十一·一 总表（gen-structure.sh 生成）','','> 锚点命中数必须=1；手工行号无效。','',
          '| 单元 | 校验锚点（grep） | 主段行号 | 必读（摘要） |','|---|---|---|---|']
    for u,s in units:
        e=R[u][1]-1
        mr=cfg.get(u,{}).get('mustread','').replace('{S}',str(s)).replace('{E}',str(e))
        if len(mr)>30: mr=mr[:28]+'…'
        rows.append("| %s | `^# %s\\. ` | %d–%d | %s |"%(u,u,s,e,mr))
    rows+=['','' ]
    L[a:b]=rows
except StopIteration: pass
# §34
try:
    a=next(i for i,l in enumerate(L) if l.startswith('## 三十四、'))
    b=next(i for i,l in enumerate(L) if i>a and l.startswith('## 三十五、'))
    F=flags(L)
    heads=[(i+1,l) for i,l in enumerate(L) if not F[i] and re.match(r'^#{1,2} ',l)]
    rows=['## 三十四、全文档段覆盖归属总表（gen-structure.sh 生成）','',
          '> 全部 `#`/`##` 段登记；未登记段=版本不得生效。','','| 行号区间 | 段 | 归属 |','|---|---|---|']
    for k,(h,l) in enumerate(heads):
        e=heads[k+1][0]-1 if k+1<len(heads) else len(L)
        mm=re.match(r'^# (\d\d)\. ',l)
        z=('工具区（非执行单元）' if mm.group(1)=='21' else ('条件分支（非主链）' if mm.group(1) in ('22','23','24') else '执行单元 %s'%mm.group(1))) if mm else ('全局增补' if l.startswith('# 三十九、') else ('附录' if l.startswith('# 附录') else '单元内小节'))
        rows.append('| %d–%d | %s | %s |'%(h,e,l[2:].strip()[:66].replace('|','/'),z))
    rows+=['','']
    L[a:b]=rows
except StopIteration: pass
open(doc,'w',encoding='utf-8').write('\n'.join(L))
print('已重写:',doc)
PY
