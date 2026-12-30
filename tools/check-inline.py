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
    if u in ('21','22','23','24'): continue
    e=len(L)
    for j in range(s,len(L)):
        if not F[j] and L[j].startswith('# '):
            e=j; break
    seg=L[s-1:e]
    l0=sum(1 for x in seg if '本步指令' in x and '读段' in x)
    w=sum(1 for x in seg if '本步指令' in x and '写盘' in x)
    lack=0
    for k,line in enumerate(seg):
        if not re.match(r'^## %s\.\d+ '%u, line): continue
        if '出口与指针' in line or re.match(r'^## %s\.0 '%u,line): continue
        if '本步定位' not in '\n'.join(seg[k:k+4]): lack+=1
    if l0<1 or w<1 or lack>0: bad.append((u,l0,w,lack))
print('  单元数:%d 不合规:%d'%(len([x for x in units if x[0] not in ('21','22','23','24')]),len(bad)))
for b in bad[:6]: print('   x 单元%s 读段=%d 写盘=%d 缺定位=%d'%b)
sys.exit(1 if bad else 0)
