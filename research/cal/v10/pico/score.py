"""Score a separately implemented CPU-filter RTL grid, without floating point tie errors."""
from pathlib import Path
from collections import Counter
from itertools import product
from math import lcm
import sys, csv, io

out = Path(__file__).resolve().parents[4]/'results/cal/v10/pico'
targets = (14,17,21,26,32,41,53,68,81)
data = {}
with (out/'stream.csv').open() as f:
    for row in csv.DictReader(f):
        n,b,p,poll,m,s,r,t,stall,copied,checksum = map(int,row.values())
        key = n,b,p,poll,s,r
        assert key not in data and m == int(s!=0) and copied==2*n*m
        assert t > 0 and (not m or stall==0)
        data[key] = t,checksum
assert len(data)==1944

methods = ['adjacent','cpu_pair','joint_pair','cpu_anchors','matched']
stats = {name:Counter() for name in methods}
counts = Counter()
lines = io.StringIO()
writer = csv.writer(lines, lineterminator='\n')
writer.writerow('words base period poll spacing R shared dma check_residual'.split() +
                [name+field for name in methods for field in ('_error','_loss')])
for n,b,p,poll,s in product([32,64,96],[2,4,8],[4,5],[0,1],[1,3]):
    L=lcm(p,2)
    def times(r):
        a,c = [data[n,b,p,poll,v,r] for v in (0,s)]
        assert a[1] == c[1]
        return a[0],c[0]
    def pred(r,d,anchor):
        q=3+(r-3)%d if anchor else 2
        return [d*h+(r-q)*(v-u) for h,u,v in zip(times(q),times(2),times(2+d))]
    residual = max(abs(x-L*y) for x,y in zip(pred(L+3,L,True),times(L+3)))//L
    counts['profiles']+=1
    counts['flagged']+=int(residual!=0)
    winners=set()
    for r in targets:
        t=times(r)
        row = [n,b,p,poll,s,r,*t,residual]
        counts['targets']+=1
        counts['shared' if t[0]<t[1] else 'dma' if t[0]>t[1] else 'tie']+=1
        winners.add((t[0]>t[1])-(t[0]<t[1]))
        for name,d,anchor in zip(methods,[1,p,L,p,L],[False,False,False,True,True]):
            values=pred(r,d,anchor)
            loss=t[values.index(min(values))]-min(t)
            err=max(abs(a-d*v) for a,v in zip(values,t))/d
            st=stats[name]
            st['misses']+=int(loss>0)
            st['inexact']+=int(err>0)
            st['max_error']=max(st['max_error'],err)
            st['worst_pct']=max(st['worst_pct'],100*loss/min(t))
            row.extend([round(err,6),loss])
        writer.writerow(row)
    counts['both_winners']+=int({-1,1}<=winners)
print(counts)
for key,item in stats.items():print(key,dict(item))
path=out/'scores.csv'
if '--save' in sys.argv:path.write_text(lines.getvalue())
else:assert path.read_text()==lines.getvalue()
