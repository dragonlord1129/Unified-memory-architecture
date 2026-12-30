"""Post-hoc review of CAL v4, no reruns or changes to the paper.
Python 3.10+. Run next to the CAL-v4 folder or pass the extracted evidence
directory as argument 1. Uses the measured cycles and the full run costs.
"""
from pathlib import Path
from statistics import median
from itertools import product
import sys, csv, json

root = (Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent/'CAL-v4')/'data'
def load(*files):
    out = {}
    for name in files:
        with (root/name).open() as f:
            for x in csv.DictReader(f):
                p = tuple(x[k] for k in 'kernel n jobs blocks pattern gap pace'.split())
                out[p,int(x['reuse']),int(x['mode'])] = tuple(int(x[k]) for k in ('cycles','period','total'))
    return out
def values(d,p,r,i=0):
    return [d[(*p[:-1],p[-1] if m==2 else '0'),r,m][i] for m in range(3)]
def gap(t):
    return t[2]-min(t[:2])
base=load('rtl/alternate.csv','rtl/triple.csv')
priority=load('rtl/priority.csv')
flips=[]
for schedule,L in [('alternate',2),('triple',6)]:
    ps=sorted({p for p,r,m in base if m==2 and p[4]==schedule})
    rs=sorted({r for p,r,m in base if p[4]==schedule and r>L+2})
    for p,r in product(ps,rs):
        g,h=[gap(values(d,p,r)) for d in (base,priority)]
        if g*h<0: flips.append((p,r,g,h,100*abs(h)/min(values(priority,p,r))))
    for d,policy in [(base,'alternating priority'),(priority,'CPU first')]:
        def cost(p,qs):
            return sum(sum(values(d,p,q,2)) for q in qs)
        print(schedule,policy,len(ps)*len(rs),'choices')
        for k,method in dict.fromkeys([(1,'I3'),(min(L,3),'counter'),(L,'counter'),(L,'line')]):
            counts=[3] if method=='I3' else ([2,L+2] if method=='line' else range(3,k+3))
            misses,losses,errors = 0,[],[]
            for p,r in product(ps,rs):
                t=values(d,p,r)
                q=2 if method=='line' else 3+(r-3)%k
                anchor=values(d,p,q)
                # Keep integer numerators for exact tie handling.
                step=([u-v for u,v in zip(values(d,p,L+2),anchor)] if method=='line'
                      else values(d,p,k+2,1))
                y=[a*k+(r-q)*b for a,b in zip(anchor,step)]
                error=t[y.index(min(y))]-min(t)
                losses.append(100*error/min(t))
                misses+=int(error>0)
                errors.extend(abs(a*k-b)/k for a,b in zip(t,y))
            print(method,k,'misses',misses,'worst loss %',round(max(losses),4),'maximum time error',
                  round(max(errors),3),'median full cycles',median(cost(p,counts) for p in ps))
        if d is base:
            print('Median direct grid cost / full calibration cost',
                  median(cost(p,rs)/cost(p,range(3,L+3)) for p in ps))
print('Reversals',len(flips),'shared to DMA',sum(g>0 for p,r,g,h,v in flips),
      'opposite',sum(g<0 for p,r,g,h,v in flips),'profiles',len({p for p,*_ in flips}))
print('Median penalty (%) if retaining old memory family among reversals',median(x[4] for x in flips))
blind=load('blind/targets.csv')
a=[values(blind,p,r) for p,r,m in blind if m==2]
print('New-kernel targets with identical shared times',sum(x==y for x,y,z in a),'of',len(a))
def board(name):
    lines=(root/'board/capture'/(name+'.jsonl')).read_text().splitlines()
    return {(a['split'],a['reuse']):a['stats'] for a in map(json.loads,lines[1:])}
c=board('fir_cal')
print('FIR R=13, order P,D')
print('I3',[c[m,3][0]+10*c[m,3][7] for m in (0,1)])
print('L=2',[c[m,3][0]+5*c[m,4][7] for m in (0,1)])
print('Observed',[board('fir_long')[m,13][0] for m in (0,1)])
