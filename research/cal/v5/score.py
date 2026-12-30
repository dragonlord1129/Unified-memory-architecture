"""Score sealed predictions. A fallback pays for all three systems at its target."""
from experiment import *
from statistics import median,mean
from collections import defaultdict,Counter
def evaluate():
    assert manifest()==json.loads((OUT/'freeze.json').read_text())
    data=table(OUT/'targets.csv');short=table(OUT/'short.csv')
    assert set(data)==set(work(LONG)) and set(short)==set(work(range(2,11)))
    sets=defaultdict(list);groups=defaultdict(list);results=[]
    with (OUT/'forecasts.csv').open() as f:
        for x in csv.DictReader(f):
            p=tuple(x[z] if z in ('kernel','pattern') else int(x[z]) for z in 'kernel n jobs blocks pattern gap pace'.split())
            r=int(x['R']);m=x['method']
            name=('band'+str(phase(p)) if p[4]=='bands' else 'irregular' if p[4].startswith('rng') else p[4])
            t=[sample(data,p,r,i)[0] for i in range(3)]
            y=[float(x['predicted_'+a]) for a in 'GPD']
            pick=int(x['pick']);assert pick==y.index(min(y))
            loss=t[pick]-min(t);cal=int(x['cal']);fb=int(x['fallback'])
            penalty=100*loss/min(t);direct=costs(data,p,[r])
            record=dict(p=p,r=r,pick=pick,t=t,y=y,loss=loss,cal=cal,fb=fb,pct=penalty,direct=direct,
                err=max(abs(a-b) for a,b in zip(y,t)),gaperr=abs((y[2]-min(y[:2]))-(t[2]-min(t[:2]))),
                inferred=int(x['period']),residual=int(x['max_residual']))
            for key in [name,'periodic' if name.startswith('band') else 'nonperiodic','all']:
                sets[key,m].append(record)
            if m=='full':groups[name].append(record)
    for (s,m),rows in sets.items():
        by=defaultdict(list)
        for x in rows:by[x['p']].append(x)
        assert all(len(v)==len(LONG) for v in by.values())
        total=sum(a['direct'] for a in rows)
        ratios=[];calibration=0
        for p,b in by.items():
            assert len({a['cal'] for a in b})==1
            cost=b[0]['cal']
            calibration+=cost
            ratios.append(sum(x['direct'] for x in b)/(cost+sum(x['direct'] for x in b if x['fb'])))
        extra=sum(x['direct'] for x in rows if x['fb'])
        misses=[x for x in rows if x['loss'] and not x['fb']]
        results.append(dict(group=s,method=m,n=len(rows),profiles=len(by),miss=len(misses),loss=sum(x['loss'] for x in misses),
            worst_pct=round(max((x['pct'] for x in misses),default=0),5),max_time_err=round(max(x['err'] for x in rows),3),
            mean_gap_err=round(mean(x['gaperr'] for x in rows),3),median_cal=median(x[0]['cal'] for x in by.values()),
            cal=calibration,fb=sum(x['fb'] for x in rows),fallback_cost=extra,direct=total,spent=calibration+extra,
            median_ratio=round(median(ratios),4),aggregate_ratio=round(total/(calibration+extra),4),
            raw_miss=sum(x['loss']>0 for x in rows),unnecessary=sum(x['fb'] and not x['loss'] for x in rows)))
    assert len(sets['all','full'])==3672
    save(results,OUT/'summary.csv')
    for k,rows in groups.items():
        print(k,len(rows),'G != P',sum(x['t'][0]!=x['t'][1] for x in rows),'unique winner',Counter('GPD'[x['t'].index(min(x['t']))] if x['t'].count(min(x['t']))==1 else 'tie' for x in rows))
    for a in results:
        if a['group'] in ('periodic','irregular','late','step','all') and a['method'] in ('one','pair','full','cpu','two','three','ols','one_trace','strict','guard','timings'):
            print(*(a[k] for k in 'group method n miss loss worst_pct max_time_err median_cal fb median_ratio aggregate_ratio raw_miss'.split()))
    return sets
if __name__=='__main__':evaluate()
