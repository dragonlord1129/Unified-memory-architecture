"""Independent checks on the boundary counts and the two numerical matrix examples."""
from pathlib import Path
from collections import Counter, defaultdict
from fractions import Fraction
import csv
root=Path(__file__).resolve().parents[3]/'results/cal'
def rows(path):
    with (root/path).open() as f:
        yield from csv.DictReader(f)

def read(path):
    times={}
    for x in rows(path):
        key=(x['kernel'],int(x['gap']),int(x['pace']),int(x['reuse']),int(x['mode']))
        assert key not in times
        times[key]=int(x['cycles'])
    return times

arch=read('rtl/triple.csv')
fresh=read('v10/dense.csv')
assert len(fresh)==7296 and not (arch.keys() & fresh.keys())
data=arch|fresh
def triple(k,g,d,r):
    return [data[k,g,d if m==2 else 0,r,m] for m in (0,1,2)]
def gap(y):return y[2]-min(y[:2])
profiles={(k,g,d) for k,g,d,r,m in fresh if m==2}
assert len(profiles)==48
shifts=Counter()
loss=[]
for p in profiles:
    pred={}
    truth={}
    for r in range(9,94):
        y=triple(*p,r)
        assert gap(y)!=0
        truth[r]=gap(y)>0
        fit=[Fraction((8-r)*a+(r-2)*b,6) for a,b in zip(triple(*p,2),triple(*p,8))]
        pred[r]=gap(fit)>=0
        loss.append(Fraction(y[fit.index(min(fit))]-min(y),min(y)))
    def boundary(seq):
        return [i for i in range(10,94) if seq[i]!=seq[i-1]]
    a,b=boundary(truth),boundary(pred)
    assert len(a)==len(b)<=1
    shifts[abs(a[0]-b[0]) if a else None]+=1
assert shifts=={None:12,0:28,1:7,2:1} and len(loss)==4080
assert sum(x>0 for x in loss)==9 and max(loss)<Fraction(33,10000)
assert [gap(triple('mat',2,0,i)) for i in (14,15,16,17)]==[604,-96,-138,-226]
serial=defaultdict(dict)
for x in rows('v8/processor.csv'):
    if (x['pattern'],x['kernel'],x['gap'],x['pace']) in [('alternate','mat','2','5'),('alternate','mat','2','0')]:
        if x['mode']=='1' or x['pace']=='5':
            serial[int(x['reuse'])][int(x['mode'])]=int(x['cycles'])
for m,expected,h in [(1,48997,-1398),(2,50029,10)]:
    delta=serial[4][m]-serial[2][m]
    assert serial[5][m]==serial[3][m]+delta==expected
    assert 2*(expected-serial[2][m]-h)==3*delta
print('Joint pair shifts in launches',shifts,'max loss %',float(100*max(loss)))
print('Two matrix crossover examples verified')
