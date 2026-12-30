"""Run calibrate, freeze and test separately. The original firmware and results are untouched."""
from study import *
import itertools,csv,hashlib,json,math
import run
run.program=generate
SEEDS=(5,19,37,53,71,101,113,137,151,193,227,251)
LONG=(11,12,13,16,19,23,29,34,40)
def profiles():
    for k,n,g,d in itertools.product(FILTERS,(128,256),(0,2,4),(0,5)):
        h=n//16
        for b in (h,h//2+1,(h+2)//3):yield k,n,2,b,'bands',g,d
        for p in [*(f'rng{s}' for s in SEEDS),'step','late']:yield k,n,2,h//8,p,g,d
def work(rs):
    for k,n,j,b,p,g,d in profiles():
        for r,m in itertools.product(rs,range(3)):
            yield k,n,j,r,b,p,m,g,d if m==2 else 0
def table(path):
    a={}
    with path.open() as f:
        for x in csv.DictReader(f):
            a[tuple(x[z] if z in ('kernel','pattern') else int(x[z]) for z in run.KEY)]=tuple(int(x[z]) for z in ('cycles','period','total'))
    return a
def sample(data,p,r,m):
    k,n,j,b,s,g,d=p
    return data[k,n,j,r,b,s,m,g,d if m==2 else 0]
def costs(data,p,qs):return sum(sample(data,p,q,m)[2] for m in range(3) for q in qs)
def phase(p):
    return math.ceil((p[1]//16)/p[3]) if p[4]=='bands' else 2
def save(rows,path):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def manifest():
    return {f.name:digest(f) for f in (HERE/'study.py',HERE/'experiment.py',HERE/'pixels.txt',HERE.parent/'run.py',OUT/'short.csv',OUT/'forecasts.csv')}
def freeze():
    assert not (OUT/'targets.csv').exists()
    d=table(OUT/'short.csv');assert set(d)==set(work(range(2,11)))
    forecasts=[]
    for p in profiles():
        cpu=phase(p);L=math.lcm(cpu,2)
        def t(q,m):return sample(d,p,q,m)[0]
        def trace(r,m,k):
            q=3+(r-3)%k
            return t(q,m)+((r-q)//k)*sample(d,p,k+2,m)[1]
        def residual(k,qs):
            return max(abs(trace(r,m,k)-t(r,m)) for r in qs for m in range(3))
        # Two independent early checks and a later pair. No schedule label enters this guard.
        guard=2;used=[3,4,5,6,9,10];err=residual(2,[5,6,9,10])
        if err>0:guard=6;used=list(range(3,11));err=residual(6,[9,10])
        for r in LONG:
            def add(method,y,qs,fallback=False,period=0,resid=0):
                forecasts.append(dict(zip('kernel n jobs blocks pattern gap pace'.split(),p),R=r,method=method,
                    predicted_G=y[0],predicted_P=y[1],predicted_D=y[2],pick=y.index(min(y)),period=period,
                    max_residual=resid,fallback=int(fallback),cal=costs(d,p,qs)))
            for name,k in [('one',1),('two',2),('three',3),('six',6),('cpu',cpu),('full',L)]:
                add(name,[trace(r,m,k) for m in range(3)],range(3,k+3),period=k)
            add('pair',[t(2,m)+(r-2)*(t(2+L,m)-t(2,m))/L for m in range(3)],[2,L+2],period=L)
            add('one_trace',[t(L+2,m)+(r-L-2)*sample(d,p,L+2,m)[1]/L for m in range(3)],[L+2],period=L)
            q=3+(r-3)%L
            add('timings',[t(q,m)+(r-q)//L*(t(2+L,m)-t(2,m)) for m in range(3)],range(2,L+3),period=L)
            qs=list(range(3,L+3));avg=sum(qs)/L
            add('ols',[sum(t(x,m) for x in qs)/L+(r-avg)*sum((x-avg)*t(x,m) for x in qs)/sum((x-avg)**2 for x in qs) for m in range(3)],qs)
            y=[trace(r,m,guard) for m in range(3)]
            margin=sorted(y)[1]-min(y)
            add('guard',y,used,margin<=2*err*math.ceil((r-2)/guard),guard,err)
            add('strict',y,used,err>0,guard,err)
    save(forecasts,OUT/'forecasts.csv')
    (OUT/'freeze.json').write_text(json.dumps(manifest(),indent=2))
    print(len(forecasts),'forecasts sealed',digest(OUT/'freeze.json'))
if __name__=='__main__':
    action=sys.argv[1]
    if action=='calibrate':
        assert not (OUT/'short.csv').exists()
        run.sweep(work(range(2,11)),OUT/'short.csv')
    elif action=='freeze':freeze()
    elif action=='test':
        assert manifest()==json.loads((OUT/'freeze.json').read_text()) and not (OUT/'targets.csv').exists()
        run.sweep(work(LONG),OUT/'targets.csv')
    else:raise ValueError(action)
