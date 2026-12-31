"""Matched R=31 timings, all 48 triple-demand profiles. Compiled models only."""
import sys,time,csv,random,os,statistics,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'v5'))
from wall_periodic import profile_data,key,load,run
L,profiles,targets,archive=profile_data('triple')
out=Path(os.environ.get('TARGET_CSV',here.parents[2]/'results/cal/v8/target.csv'))
methods={'direct':[31],'specific':[2,7,8],'all':list(range(2,9))}
def measure(name,path):
    start=time.perf_counter()
    grid=sorted({key(p,r,m) for p in profiles for r in methods[name] for m in range(3)})
    run.sweep(grid,path)
    data=load(path)
    estimates={}
    for p in profiles:
        for m in range(3):
            def t(i):return data[key(p,i,m)]
            estimates[key(p,31,m)]=t(31) if name=='direct' else t(7)+4*(t(8)-t(2))
        min(range(3),key=lambda m:estimates[key(p,31,m)])
    elapsed=time.perf_counter()-start
    assert len(data)==len(grid) and all(archive[k]==v for k,v in (data|estimates).items())
    return len(grid),elapsed
if '--run' in sys.argv:
    os.environ['CAL_WORKERS']='6'
    rng=random.Random(24842)
    with tempfile.TemporaryDirectory() as tmp,out.open('x') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['round','position','method','runs','seconds'])
        for i in range(7):
            for j,m in enumerate(rng.sample(list(methods),3)):
                w.writerow([i+1,j+1,m,*measure(m,Path(tmp)/'runs.csv')])
                f.flush()
rows=list(csv.DictReader(out.open()))
for m in methods:
    a=[r for r in rows if r['method']==m]
    assert len(a)==7 and len({r['round'] for r in a})==7 and all(int(r['runs'])==96*len(methods[m]) for r in a)
    s=[float(r['seconds']) for r in a]
    print(m,min(s),statistics.median(s),max(s))
