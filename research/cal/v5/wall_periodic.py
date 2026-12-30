"""Wall-clock replay for the six original kernels under alternating arbitration."""
import csv, os, random, sys, tempfile, time
from pathlib import Path
from statistics import median
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import run

OUT=run.OUT.parent/'v5'
METHODS=('totals','direct')
# Build profiles and the list of test points from keys only.
def load(file):
    with file.open() as stream:
        return {tuple(x[k] if k in ('kernel','pattern') else int(x[k]) for k in run.KEY):
                int(x['cycles']) for x in csv.DictReader(stream)}


def profile_data(phase):
    archived=load(run.OUT/(phase+'.csv'))
    L=2 if phase=='alternate' else 6
    profiles=sorted({(k,n,j,b,s,g,d) for k,n,j,r,b,s,m,g,d in archived if m==2})
    targets=sorted({q[3] for q in archived if q[3]>L+2})
    assert len(profiles)==48 and len(targets)==(8 if L==2 else 9)
    return L,profiles,targets,archived


def key(p,r,m):
    k,n,j,b,s,g,d=p
    return k,n,j,r,b,s,m,g,d if m==2 else 0


def measure(phase, method, path):
    L,profiles,targets,archived=profile_data(phase)
    start=time.perf_counter_ns()
    qs=targets if method=='direct' else range(2,L+3)
    grid=sorted({key(p,r,m) for r in qs for p in profiles for m in range(3)})
    run.sweep(grid,path)
    data=load(path)
    pred={}
    picks=[]
    for p in profiles:
        for r in targets:
            y=[]
            for m in range(3):
                def t(x):return data[key(p,x,m)]
                if method=='direct':
                    v=t(r)
                else:
                    q=3+(r-3)%L
                    v=t(q)+(r-q)//L*(t(2+L)-t(2))
                pred[key(p,r,m)]=v
                y.append(v)
            picks.append(y.index(min(y)))
    seconds=(time.perf_counter_ns()-start)/1e9
    assert len(picks)==48*len(targets) and len(data)==len(grid)
    assert all(archived[k]==v for k,v in (data|pred).items())
    return len(grid),seconds


def report(path):
    with path.open() as f:rows=list(csv.DictReader(f))
    assert len(rows)==20
    for phase in ('alternate','triple'):
        for method in METHODS:
            a=[r for r in rows if r['phase']==phase and r['method']==method]
            assert sorted(int(x['round']) for x in a)==list(range(1,6))
            seconds=[float(r['seconds']) for r in a]
            print(phase,method,a[0]['simulations'],min(seconds),median(seconds),max(seconds))


if __name__=='__main__':
    if len(sys.argv)==1:
        report(OUT/'wall_periodic.csv')
    else:
        dest=Path(sys.argv[1])
        os.environ['CAL_WORKERS']='6'
        rng=random.Random(608)
        with tempfile.TemporaryDirectory() as temp,dest.open('x',newline='') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(['round','position','phase','method','simulations','seconds'])
            for i in range(5):
                order=[(s,m) for s in ('alternate','triple') for m in METHODS]
                rng.shuffle(order)
                for j,(phase,method) in enumerate(order):
                    n,elapsed=measure(phase,method,Path(temp)/'trial.csv')
                    w.writerow([i+1,j+1,phase,method,n,elapsed])
                    f.flush()
                    print(i+1,phase,method,elapsed,flush=True)
        report(dest)
