from pathlib import Path
import sys,os
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'v5'))
from experiment import table,sample,run,ROOT,OUT
from workload import program
run.program=program
extra='--extra' in sys.argv
run.BUILD=ROOT/'build/v6'/('slow' if extra else 'dual')
a=table(OUT.parent/'rtl/alternate.csv')|table(OUT.parent/'rtl/triple.csv')
dest=OUT.parent/'v6'/('slow/periodic.csv' if extra else 'periodic.csv')
os.environ['CAL_WORKERS']='2'
if not dest.exists():run.sweep([x for x in a if x[6]==1],dest)
b=table(dest)
assert b.keys()=={x for x in a if x[6]==1}
data=a|b
for s,L in [('alternate',2),('triple',6)]:
    rows=[]
    for k,n,j,r,v,pat,m,g,d in a:
        if pat!=s or m!=2 or r<=L+2:continue
        p=k,n,j,v,pat,g,d
        def t(i,c=data):return [sample(c,p,i,m)[0] for m in (1,2)]
        def gap(y):return y[1]-y[0]
        y=t(r)
        q=3+(r-3)%L
        pred=[x+(r-q)//L*(z-u) for x,z,u in zip(t(q),t(L+2),t(2))]
        one=[x+(r-3)*sample(data,p,3,m)[1] for m,x in zip((1,2),t(3))]
        def loss(h):return y[h.index(min(h))]-min(y)
        rows.append((gap(y)*gap(t(r,a))<0,gap(y)<0,loss(one)>0,loss(pred)>0,max(abs(x-z) for x,z in zip(y,pred)),100*loss(one)/min(y),gap(y)==0))
    print(s,len(rows),'flips, DMA wins, one-step misses, matched misses, max error',*[sum(x) for x in list(zip(*rows))[:4]],max(x[4] for x in rows),'worst one-step loss %',max(x[5] for x in rows),'ties',sum(x[6] for x in rows))
