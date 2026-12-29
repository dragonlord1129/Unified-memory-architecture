"""Frozen prospective comparison. Run 'calibrate' before 'score' in an empty directory."""
import csv
import hashlib
import json
import sys
from pathlib import Path
from run import sweep

PROFILES = [(k, n, b, p, gap, pace)
            for k in ('shuffle', 'coupled')
            for n in (80, 128)
            for b in (2, 6)
            for p in ('stride', 'burst17', 'burst83')
            for gap in (0, 2, 4) for pace in (0, 5)]
TARGETS = (5, 8, 11, 16, 23, 32, 40)
METHODS = ('two23', 'interval23', 'ols123', 'interval123')
KEY = ['kernel','n','blocks','pattern','gap','pace','R','method']


def cases(counts):
    for k,n,b,p,g,d in PROFILES:
        for r in counts:
            for m in range(3):
                yield k,n,4,r,b,p,m,g,d if m == 2 else 0


def load(path):
    with path.open() as f:
        return {(a['kernel'],int(a['n']),int(a['blocks']),a['pattern'],int(a['gap']),
                 int(a['pace']),int(a['reuse']),int(a['mode'])):
                tuple(int(a[z]) for z in ('cycles','total','period')) for a in csv.DictReader(f)}


def select(data, profile, r, m):
    return data[(*profile[:-1],profile[-1] if m==2 else 0,r,m)]


def predict(method, r, rows):
    a,b,c = (v[0] for v in rows)
    if method == 'two23':
        return b+(r-2)*(c-b)
    if method == 'ols123':
        return (a+b+c)/3+(r-2)*(c-a)/2
    base = 2+r%2
    return rows[base-1][0]+(r-base)*rows[2][2]


def forecast(data):
    for profile in PROFILES:
        calibration = [[select(data,profile,x,m) for x in (1,2,3)] for m in range(3)]
        for r in TARGETS:
            for method in METHODS:
                costs = sum(y[1] for arch in calibration for y in arch[-(3 if '123' in method else 2):])
                times = [predict(method,r,arch) for arch in calibration]
                pick = min(range(3),key=times.__getitem__)
                yield [*profile,r,method,costs,*times,pick,int(profile[3]!='stride')]


def save(path,header,rows):
    with path.open('x') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(header)
        w.writerows(rows)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(stage,out):
    cal=out/'calibration.csv'
    target=out/'targets.csv'
    pred=out/'predictions.csv'
    lock=out/'freeze.json'
    sources=[Path(__file__), Path(__file__).with_name('workload.py'), cal, pred]
    if stage=='calibrate':
        out.mkdir(parents=True,exist_ok=False)
        sweep(cases((1,2,3)),cal)
        save(pred,KEY+['budget','global','precise','dma','pick','fallback'],forecast(load(cal)))
        lock.write_text(json.dumps({p.name:digest(p) for p in sources},indent=2)+'\n')
        print(digest(lock))
        return
    if stage not in ('score','audit') or json.loads(lock.read_text())!={p.name:digest(p) for p in sources}:
        raise ValueError('Invalid stage or changed calibration')
    if stage=='score':
        if target.exists(): raise FileExistsError(target)
        sweep(cases(TARGETS),target)
    actual=load(target)
    groups={}
    with pred.open() as f:
        for row,expected in zip(list(csv.reader(f))[1:],forecast(load(cal)),strict=True):
            if row!=list(map(str,expected)): raise ValueError('forecast mismatch')
            profile=tuple(expected[:6])
            r,method,cost,*rest=expected[6:]
            times=[select(actual,profile,r,m)[0] for m in range(3)]
            loss=times[rest[3]]-min(times)
            unique=times.count(min(times))==1
            key=('irregular' if rest[4] else 'fixed',method)
            a=groups.setdefault(key,[0]*10)
            a[0]+=1
            a[1]+=unique
            a[2]+=loss>0
            a[3]+=loss
            a[4]=max(a[4],loss)
            a[5]=max(a[5],100*loss/min(times))
            a[6]+=sum(abs(t-y) for t,y in zip(times,rest[:3]))
            a[7]+=rest[4]
            if r==TARGETS[0]: a[8]+=cost
            if rest[4]: a[9]+=sum(select(actual,profile,r,m)[1] for m in range(3))
    rows=[]
    for key,a in groups.items():
        a[6]=round(a[6]/(3*a[0]),3)
        a[5]=round(a[5],4)
        rows.append([*key,*a])
    summary=out/'summary.csv'
    if stage=='score':
        save(summary,'schedule method decisions unique wrong loss worst worst_pct mae fallback calibration_cycles fallback_cycles'.split(),rows)
    elif list(csv.reader(summary.read_text().splitlines()))[1:]!=[list(map(str,x)) for x in rows]:
        raise ValueError('summary mismatch')
    print(summary.read_text())

if __name__=='__main__':
    main(sys.argv[1],Path(sys.argv[2]))
