"""Use only labelled short runs to predict the complete long grid."""
import csv
from statistics import mean,median
from collections import Counter
from run import KEY,OUT
from protocol import *
from experiment import cases

def write(file,rows):
    with (OUT/file).open('w') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)

def load():
    data={}
    for x in csv.DictReader((OUT/'dependent.csv').open()):
        v={k:(s if k in ('kernel','pattern') else int(s)) for k,s in x.items()}
        key=tuple(v[k] for k in KEY)
        assert key not in data
        data[key]=v
    assert set(data)==set(cases())
    return data

def analyze(data):
    rows=[]
    for group,profiles in [('dev',DEV),('test',TEST)]:
        for k,n,j,b,p in profiles:
            for g in GAPS:
                for d in PACES:
                    def raw(m,h,r):return data[k,n,h,r,b,p,m,g,d if m==2 else 0]
                    for method in METHODS:
                        if method=='extrapolated' and j<4:continue
                        pts=points(method,j)
                        cost=sum(raw(m,h,r)['cycles'] for h,r in pts for m in range(3))
                        full=sum(raw(m,h,r)['total'] for h,r in pts for m in range(3))
                        def calibrated(m,h,r):
                            assert (h,r) in pts and r<=3
                            return raw(m,h,r)
                        for r in GRID:
                            est=[predict(method,j,r,lambda h,z:calibrated(m,h,z)) for m in range(3)] if pts else None
                            select=min(range(3),key=est.__getitem__) if pts else METHODS.index(method)
                            times=[raw(m,j,r)['cycles'] for m in range(3)]
                            best=min(times)
                            loss=times[select]-best
                            errs=[abs((est[m]-est[0])-(times[m]-times[0])) for m in (1,2)] if pts else []
                            rows.append(dict(cohort=group,kernel=k,n=n,jobs=j,blocks=b,pattern=p,gap=g,pace=d,
                                reuse=r,method=method,pick=select,win=times.index(best),ties=times.count(best),
                                loss=loss,penalty_pct=100*loss/best,cal_cycles=cost,cal_total=full,
                                mean_gap_error=mean(errs) if pts else '',max_gap_error=max(errs) if pts else '',
                                **{f't{i}':v for i,v in enumerate(times)},
                                **{f'p{i}':v for i,v in enumerate(est or ['']*3)}))
    write('decisions.csv',rows)
    summary=[]
    for group in ('dev','test'):
        for method in METHODS:
            q=[x for x in rows if x['cohort']==group and x['method']==method]
            e=[x['loss'] for x in q]
            summary.append(dict(cohort=group,method=method,N=len(q),optimal=e.count(0),loss=sum(e),
                      worst=max(e),worst_pct=round(max(x['penalty_pct'] for x in q),5),
                      mean_abs_gap=round(mean(x['mean_gap_error'] for x in q),3) if q[0]['mean_gap_error']!='' else '',
                      max_abs_gap=max(x['max_gap_error'] for x in q),
                      median_cal=median(x['cal_cycles'] for x in q),median_total=median(x['cal_total'] for x in q)))
    write('summary.csv',summary)
    q=[x for x in rows if x['method']=='period' and x['cohort']=='test']
    print('wins with ties assigned to first',Counter((x['win'],x['ties']) for x in q))
    print('period spreads',Counter(x['longest']-x['shortest'] for x in data.values()).most_common(12))
    print('GPU outputs',sum(v['checked']*v['reuse'] for v in data.values()))
    for m in range(3):
        a=max(q,key=lambda x:min(x['t'+str(i)] for i in range(3) if i!=m)-x['t'+str(m)])
        print('best example',m,a)
if __name__=='__main__':analyze(load())
