#!/usr/bin/env python3
import re,sys
p=sys.argv[1]
L=open(p,encoding='utf-8').read().split('\n')
f=False;F=[]
for l in L:
    if l.strip().startswith('```'):
        f=not f; F.append(True); continue
    F.append(f)
units=[(m.group(1),i+1) for i,l in enumerate(L) if not F[i] and (m:=re.match(r'^# (\d\d)\. ',l))]
bad=[]
for u,s in units:
    if u=='21': continue
    e=len(L)
    for j in range(s,len(L)):
        if not F[j] and L[j].startswith('# '):
            e=j; break
    seg='\n'.join(L[s-1:e])
    r=len(re.findall(r'> \*\*本步指令\*\*（读段）',seg))
    w=len(re.findall(r'> \*\*本步指令\*\*（写盘＋校验）',seg))
    if r<1 or w<1: bad.append((u,r,w))
print('  单元数:%d 内联缺失:%d'%(len([x for x in units if x[0]!='21']),len(bad)))
for b in bad[:5]: print('   x 单元%s 读段%d 写盘%d'%b)
sys.exit(1 if bad else 0)
