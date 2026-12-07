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
    seg=L[s-1:e]
    txt='\n'.join(seg)
    l0=len(re.findall(r'> \*\*本步指令\*\*（单元读段·R0\.2-g）',txt))
    w=len(re.findall(r'> \*\*本步指令\*\*（写盘＋校验）',txt))
    # 每个 NN.x (x>=1, 非出口) 应有定位
    secs=[x for x in seg if re.match(r'^## %s\.(\d+) '%u, x) and '出口与指针' not in x and not re.match(r'^## %s\.0 '%u,x)]
    lack=0
    for k,line in enumerate(seg):
        if not re.match(r'^## %s\.\d+ '%u, line): continue
        if '出口与指针' in line or re.match(r'^## %s\.0 '%u,line): continue
        window='\n'.join(seg[k:k+4])
        if '本步定位' not in window: lack+=1
    if l0<1 or w<1 or lack>0: bad.append((u,l0,w,lack))
print('  单元数:%d 不合规:%d'%(len([x for x in units if x[0]!='21']),len(bad)))
for b in bad[:6]: print('   x 单元%s L0=%d 写盘=%d 缺定位=%d'%b)
sys.exit(1 if bad else 0)
