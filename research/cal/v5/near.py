"""Secondary, forecast-selected stress test. Separate from the primary grid."""
import sys, json, csv
from statistics import mean
from odd import OUT, HERE, PROFILES, TARGETS, METHODS, get, read, predict, digest, verify, run

DEST=OUT/'near'
def gap(t):
    return t[2]-min(t[:2])


def forecasts():
    cal=read(OUT/'calibration.csv')
    for p in PROFILES:
        if p[3]!='stride':
            continue
        def times(r,method):
            return [predict(cal,p,r,m,method) for m in range(3)]
        selected=set()
        for method in ['adjacent','odd']:
            values=[(gap(times(r,method)),r) for r in range(4,96) if r not in TARGETS]
            if min(values)[0]<0<max(values)[0]:
                for sign in (-1,1):
                    selected.add(min((abs(g),r) for g,r in values if sign*g>0)[1])
                selected.update(r for g,r in values if g==0)
        for r in sorted(selected):
            for method in METHODS:
                y=times(r,method)
                yield (*p,r,method,*y,y.index(min(y)))


def signature():
    return {f.name:digest(f) for f in (HERE/'near.py',OUT/'freeze.json',DEST/'predictions.csv')}


def grid(rows):
    return sorted({(k,n,4,r,b,s,m,g,d if m==2 else 0)
                   for k,n,b,s,g,d,r,*a in rows for m in range(3)})


def score(rows):
    actual=read(DEST/'targets.csv')
    assert len(actual)==len(grid(rows))
    for method in METHODS:
        losses=[];errors=[];pct=[];clock=[]
        for row in rows:
            p=row[:6]
            r,rule,*y=row[6:]
            if rule!=method:
                continue
            pick=y.pop()
            t=[get(actual,p,r,m)[0] for m in range(3)]
            losses.append(t[pick]-min(t))
            pct.append(100*losses[-1]/min(t))
            errors.append(abs(gap(y)-gap(t)))
            clock.extend(abs(x-v) for x,v in zip(t,y))
        yield [method,len(losses),sum(v>0 for v in losses),sum(losses),round(max(pct),5),
               round(mean(errors),5),round(max(clock),5)]


if __name__=='__main__':
    verify()
    stage=sys.argv[1]
    rows=list(forecasts())
    header='kernel n blocks pattern gap pace R method G P D pick'.split()
    assert all(x[6] not in TARGETS for x in rows)
    print('Profiles',len({x[:6] for x in rows}),'decisions',len({x[:7] for x in rows}),'simulations',len(grid(rows)))
    if stage=='freeze':
        DEST.mkdir(exist_ok=False)
        with (DEST/'predictions.csv').open('x',newline='') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(header)
            w.writerows(rows)
        (DEST/'lock.json').write_text(json.dumps(signature(),indent=2)+'\n')
    elif stage in ('target','audit'):
        assert json.loads((DEST/'lock.json').read_text())==signature()
        with (DEST/'predictions.csv').open() as f:
            assert list(csv.reader(f))==[header]+[list(map(str,x)) for x in rows]
        if stage=='target':
            if (DEST/'targets.csv').exists():raise FileExistsError('Use a fresh extract')
            run.sweep(grid(rows),DEST/'targets.csv')
        out=[['method','n','misses','lost_cycles','worst_pct','gap_mae','max_time_error'],*score(rows)]
        if stage=='target':
            with (DEST/'summary.csv').open('x',newline='') as f:
                csv.writer(f,lineterminator='\n').writerows(out)
        with (DEST/'summary.csv').open() as f:
            assert list(csv.reader(f))==[list(map(str,x)) for x in out]
        for x in out:print(*x)
    else:raise ValueError(stage)
