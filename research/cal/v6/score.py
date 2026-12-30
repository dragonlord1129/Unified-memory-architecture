from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v5'))
from odd import *
verify()
dest=OUT.parents[1]/'v6'
if '--extra' in sys.argv:dest=dest/'slow'
def merged(f):
    a=read(OUT/f)
    b=read(dest/f)
    assert len(b)*4==len(a)
    print(f,len(b),'changed',sum(a[k][0]!=v[0] for k,v in b.items()))
    return a|b
cal=merged('calibration.csv')
long=merged('targets.csv')
orig=read(OUT/'targets.csv')
for fixed in (True,False):
    pairs=[(p,r) for p in PROFILES if (p[3]=='stride')==fixed for r in TARGETS]
    def y(p,r,d):return [get(d,p,r,m)[0] for m in (1,2)]
    print('fixed',fixed,len(pairs),'DMA wins',sum(b<a for p,r in pairs for a,b in [y(p,r,long)]),'strict reversals',sum((a-b)*(c-d)<0 for p,r in pairs for a,b in [y(p,r,long)] for c,d in [y(p,r,orig)]))
    for method in METHODS:
        losses=[];err=[]
        for p,r in pairs:
            t=y(p,r,long)
            pred=[predict(cal,p,r,m,method) for m in (1,2)]
            losses.append(t[pred.index(min(pred))]-min(t))
            err.extend(abs(x-z) for x,z in zip(t,pred))
        print(method,sum(v>0 for v in losses),max(losses),max(err))
