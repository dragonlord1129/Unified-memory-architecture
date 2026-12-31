"""Replay locked target keys. Exploratory intervention, not a fresh holdout."""
import csv,sys,statistics,io
from pathlib import Path
import control
from odd import OUT,read,get,run,PROFILES,cases
from near import forecasts,grid
dest=OUT.parents[1]/'v8'
ps=[p for p in PROFILES if p[3]=='stride']
targets=sorted({row[:7] for row in forecasts()})
assert len(targets)==75
if '--run' in sys.argv:
    run.sweep(cases([1,2,3,4],ps),dest/'calibration.csv')
    run.sweep(grid(forecasts()),dest/'targets.csv')
baseline=read(OUT/'near/targets.csv')
for name,path in [('original',OUT),('padded',dest)]:
    c=read(path/'calibration.csv')
    t=read((path/'near' if path==OUT else path)/'targets.csv')
    if name=='original':c.update(read(dest/'original4.csv'))
    def gap(a):return a[2]-min(a[:2])
    def values(src,p,r):return [get(src,p,r,m)[0] for m in range(3)]
    rows=[]
    for *p,r in targets:
        y=values(t,p,r)
        if name=='padded':
            base=values(baseline,p,r)
            assert base[:2]==y[:2]
        for i,j in [(1,2),(2,3),(1,3),(2,4)]:
            if r<=j:continue
            u,v=values(c,p,i),values(c,p,j)
            z=[b+(r-j)*(b-a)/(j-i) for a,b in zip(u,v)]
            loss=y[z.index(min(z))]-min(y)
            rows.append([*p,r,i,j,gap(y),gap(z),loss,100*loss/min(y),abs(gap(z)-gap(y))])
    print(name)
    with io.StringIO() as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow('kernel n blocks pattern gap pace R i j actual predicted lost pct abs_error'.split())
        w.writerows(rows)
        assert len(rows)==300
        expected=dest/(name+'.csv')
        if '--run' in sys.argv:expected.write_text(f.getvalue())
        else:assert expected.read_text()==f.getvalue()
    for ij in sorted({tuple(x[7:9]) for x in rows}):
        a=[x for x in rows if tuple(x[7:9])==ij]
        print(ij,len(a),sum(x[-3]>0 for x in a),sum(x[-3] for x in a),max(x[-2] for x in a),statistics.mean(x[-1] for x in a),max(x[-1] for x in a))
