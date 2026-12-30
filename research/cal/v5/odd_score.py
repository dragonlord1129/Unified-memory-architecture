"""Recompute retrospective and prospective performance, before any fallback."""
from collections import defaultdict
import csv
from statistics import mean, median
from odd import OUT, ROOT, METHODS, PROFILES, TARGETS, get, read, verify, forecasts, cases
from itertools import product


def report(name, source, profiles):
    cal=read(source/'calibration.csv')
    actual=read(source/'targets.csv')
    assert len(cal)==len(cases((1,2,3),profiles))
    assert len(actual)==len(cases(TARGETS,profiles))
    fixed = defaultdict(list)
    for row in forecasts(cal,profiles):
        p=tuple(row[:6])
        r,method,*pred=row[6:]
        pick=pred.pop()
        t=[get(actual,p,r,m)[0] for m in range(3)]
        cost=sum(get(cal,p,q,m)[2] for q in METHODS[method] for m in range(3))
        fixed[('fixed' if p[3]=='stride' else 'irregular',method)].append(
            (p,r,pred,t,pick,t[pick]-min(t),cost))
    def gap(x):
        return x[2]-min(x[:2])
    for (group,method), rows in fixed.items():
        costs={p:cost for p,r,y,t,i,l,cost in rows}
        out=dict(dataset=name,group=group,method=method,n=len(rows),
                 unique=sum(t.count(min(t))==1 for p,r,y,t,i,l,c in rows),
                 misses=sum(l>0 for p,r,y,t,i,l,c in rows),
                 lost_cycles=sum(l for p,r,y,t,i,l,c in rows),
                 worst_pct=round(max(100*l/min(t) for p,r,y,t,i,l,c in rows),5),
                 gap_mae=round(mean(abs(gap(y)-gap(t)) for p,r,y,t,i,l,c in rows),5),
                 max_time_error=round(max(abs(u-v) for p,r,y,t,i,l,c in rows for u,v in zip(y,t)),5),
                 calibration=sum(costs.values()),median_cost=median(costs.values()),
                 distinct_shared=sum(t[0]!=t[1] for p,r,y,t,i,l,c in rows))
        print(*out.values())
        yield out


def compute():
    verify()
    old = list(product(('shuffle','coupled'),(80,128),(2,6),('stride','burst17','burst83'),(0,2,4),(0,5)))
    return [*report('previous',ROOT/'results/cal/blind',old),*report('flux',OUT,PROFILES)]


if __name__=='__main__':
    import sys
    rows=compute()
    path=OUT/'summary.csv'
    if sys.argv[1:]==['save']:
        with path.open('x',newline='') as f:
            w=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
    else:
        with path.open() as f:
            assert list(csv.DictReader(f))==[{k:str(v) for k,v in x.items()} for x in rows]
