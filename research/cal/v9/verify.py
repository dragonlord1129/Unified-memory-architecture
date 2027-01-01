"""Independent integer replay for both arbitration policies, one row per target."""
import csv,sys,math,io
from pathlib import Path
from collections import Counter
root=Path('results/cal')
def load(*paths):
    records={}
    for path in paths:
        with path.open() as f:
            for x in csv.DictReader(f):
                key=tuple(x[k] if k in ('kernel','pattern') else int(x[k]) for k in 'kernel n jobs blocks pattern gap pace reuse mode'.split())
                assert key not in records
                records[key]=x
    assert len(records)==2688
    return records
a=load(root/'rtl/alternate.csv',root/'rtl/triple.csv')
b=load(root/'v5/priority.csv')
assert a.keys()==b.keys()
if '--fresh' in sys.argv:
    for filename,old in [('alternate_policy',a),('priority',b)]:
        new=load(Path('build/v9')/(filename+'.csv'))
        assert new==old, next((k for k in old if new.get(k)!=old[k]),'extra keys')
        print(filename,len(new),'RTL records identical')
buf=io.StringIO()
w=csv.writer(buf,lineterminator='\n')
w.writerow('policy kernel n jobs blocks pattern gap pace R G P D adj_G adj_P adj_D pick lost_cycles loss_pct max_error'.split())
miss=Counter()
losses=[]
errors=[]
for policy,data in [('A',a),('C',b)]:
    for key in sorted(data):
        *profile,pace,r,m=key
        p={'alternate':2,'triple':3}[profile[4]]
        L=math.lcm(2,p)
        if m!=2 or r<=L+2:continue
        def t(i):
            return [int(data[*profile,pace if j==2 else 0,i,j]['cycles']) for j in range(3)]
        y=t(r)
        adj=[v+(r-3)*(v-u) for u,v in zip(t(2),t(3))]
        assert adj==[(r-2)*v-(r-3)*u for u,v in zip(t(2),t(3))]
        q=3+(r-3)%L
        assert y==[z+(r-q)//L*(v-u) for z,v,u in zip(t(q),t(L+2),t(2))]
        pick=adj.index(min(adj))
        lost=y[pick]-min(y)
        pct=100*lost/min(y)
        err=max(abs(u-v) for u,v in zip(adj,y))
        miss[p,policy]+=int(lost>0)
        losses.append(pct);errors.append(err)
        w.writerow([policy,*profile,pace,r,*y,*adj,'GPD'[pick],lost,f'{pct:.9f}',err])
print(miss,len(losses),[sum(v>x for v in losses) for x in (0,1,2,5)],max(losses),max(errors))
assert len(losses)==1632 and [sum(v>x for v in losses) for x in (0,1,2,5)]==[126,94,63,27]
assert round(max(losses),2)==16.90
out=root/'v9/adjacent.csv'
if '--save' in sys.argv:out.write_text(buf.getvalue())
else:assert out.read_text()==buf.getvalue()
