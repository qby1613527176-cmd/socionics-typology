#!/usr/bin/env python3
"""条件分支22–24机械校验：标题/定位/交叉引用/职责状态/旧残留。
只校验可机械判定的项；不替代真实 R1 案例演练。"""
import re, sys
p=sys.argv[1] if len(sys.argv)>1 else 'references/19-typing-workflow.md'
S=open(p,encoding='utf-8').read(); L=S.split('\n')
def unit(start,end):
    a=next((i for i,l in enumerate(L) if l.startswith(start)),None)
    b=next((i for i,l in enumerate(L) if l.startswith(end)),None)
    return '\n'.join(L[a:b]) if a is not None and b is not None and b>a else ''
U={'22':unit('# 22. ','# 23. '),'23':unit('# 23. ','# 24. '),'24':unit('# 24. ','# 三十九、')}
E=[]
for k,v in U.items():
    if not v: E.append(f'缺单元{k}')
# headings unique and locators unique
heads=[m.group(1) for l in L if (m:=re.match(r'^#{1,3} (2[234]\.[0-9]+(?:\.[0-9]+)*) ',l))]
for h in sorted(set(heads)):
    if heads.count(h)!=1: E.append(f'重复标题 {h}')
for m in re.finditer(r"tools/section\.sh references/19-typing-workflow\.md '([^']+)'",S):
    pat=m.group(1)
    try: n=sum(1 for l in L if re.search(pat,l))
    except re.error: E.append(f'定位正则错误 {pat}'); continue
    if n!=1: E.append(f'定位不唯一 {pat} ({n})')
# required contents
req={
 '22':['22.1.2 01–20 实际产物接口表','D01–D32','Diff-ID','DT-ID 域覆盖清单','Diff-ID→待建 Need-ID 理论需求清单','最低清单，不是完整预期产物清单','唯一正式定义在 20.8A'],
 '23':['23.1.1 20.8A 四项逐项裁定','条件1（依 20.8A 原文）','两层逻辑先分清','R0.10b 交叉规则','已冻结、尚未实际发出','24.1 回答回收'],
 '24':['24.2.2 最低依赖/回退矩阵','所有真实收到的补充回答','20.11 出口与指针','文档维护（仅维护者改版时；非执行）'],
}
for k,arr in req.items():
    for x in arr:
        if x not in U[k]: E.append(f'{k}缺内容 {x}')
# no stale 22.2 in units; no time terms
for k,v in U.items():
    for x in ['22.2']:
        if x in v: E.append(f'{k}含旧引用 {x}')
    for x in ['答题窗口','期限计算','未响应判定','延期']:
        if x in v: E.append(f'{k}含时间机制残留 {x}')
# duplicate matrix row
if U['24'].count('影响位置假设/独占信号/候选位置')!=1: E.append('24.2矩阵位置行重复/缺失')
# direct authority order presence
if '不要求此前已经识别出关键未决差异' not in S: E.append('缺入口不预设关键未决声明')
if '进入**补问决策审查**时' not in S: E.append('20.8A入口未先22.1')
if '20.8A 输出闸门后/补问决策入口' not in S: E.append('01.1入口未同步')
# report
if E:
    print('BRANCH 22–24: FAIL')
    for x in E[:30]: print('  ✘',x)
    sys.exit(1)
print('BRANCH 22–24: PASS（定位唯一、职责/入口/状态/旧残留机械检查通过；不含真实案例演练）')
