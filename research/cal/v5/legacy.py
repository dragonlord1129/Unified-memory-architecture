"""Retrospective, matched-profile replay. Report strict sign reversals separately from prediction errors."""
from experiment import *
from statistics import median
from collections import Counter
def legacy():
    a=table(OUT.parent/'rtl/alternate.csv')|table(OUT.parent/'rtl/triple.csv')
    b=table(OUT/'priority.csv')
    assert len(a)==len(b)==2688 and a.keys()==b.keys()
    def dma(f):return sorted(tuple(sorted(x.items())) for x in csv.DictReader(f.open()) if x['mode']=='2')
    assert sorted(dma(OUT.parent/'rtl/alternate.csv')+dma(OUT.parent/'rtl/triple.csv'))==dma(OUT/'priority.csv')
    def gap(t):return t[2]-min(t[:2])
    def times(d,p,r):return [sample(d,p,r,m)[0] for m in range(3)]
    flips=[];metrics=[];points=[]
    for sched,L in [('alternate',2),('triple',6)]:
        keys=sorted({(k,n,j,bb,pat,g,d) for k,n,j,r,bb,pat,m,g,d in a if pat==sched and m==2})
        counts=sorted({r for k,n,j,r,bb,pat,m,g,d in a if pat==sched and r>L+2})
        assert len(keys)==48
        for p in keys:
            for r in counts:
                x,y=times(a,p,r),times(b,p,r)
                if gap(x)*gap(y)<0:
                    flips.append(dict(zip('kernel n jobs blocks pattern gap pace'.split(),p),R=r,old_gap=gap(x),new_gap=gap(y),
                        penalty=100*abs(gap(y))/min(y)))
        for policy,d in [('alternating',a),('CPU',b)]:
            anchors=range(3,L+3)
            for r in counts:
                ratios=[costs(d,p,anchors)/costs(d,p,[r]) for p in keys]
                points.append(dict(schedule=sched,policy=policy,R=r,median_cal_over_direct=median(ratios),more_expensive=sum(v>1 for v in ratios)))
            for method,l in [('one',1),('cpu',min(3,L)),('full',L),('pair',L),('timings',L),('one_trace',L),('two',2),('ols',L)]:
                qs={'pair':[2,2+l],'timings':range(2,l+3),'one_trace':[l+2]}.get(method,range(3,l+3))
                err=[];loss=[];pct=[];cal=[];direct=[]
                for p in keys:
                    cal.append(costs(d,p,qs));direct.append(costs(d,p,counts))
                    for r in counts:
                        y=[];t=times(d,p,r)
                        for m in range(3):
                            def z(q):return sample(d,p,q,m)[0]
                            q=3+(r-3)%l
                            h=sample(d,p,l+2,m)[1]
                            if method in ('pair','timings'):h=z(l+2)-z(2)
                            if method=='pair':q=2
                            if method=='one_trace':q=l+2
                            pred=z(q)+(r-q)*h/l
                            if method=='ols':
                                avg=sum(qs)/len(qs)
                                pred=sum(z(i) for i in qs)/len(qs)+(r-avg)*sum((i-avg)*z(i) for i in qs)/sum((i-avg)**2 for i in qs)
                            y.append(pred)
                        err.append(max(abs(i-j) for i,j in zip(t,y)))
                        loss.append(t[y.index(min(y))]-min(t));pct.append(100*loss[-1]/min(t))
                if method=='full':assert max(err)==0
                metrics.append(dict(schedule=sched,policy=policy,method=method,n=len(err),miss=sum(v>0 for v in loss),cycles_lost=sum(loss),worst_pct=max(pct),
                    max_error=max(err),median_cost=median(cal),median_ratio=median(v/c for v,c in zip(direct,cal)),aggregate_ratio=sum(direct)/sum(cal)))
    save(flips,OUT/'reversals.csv');save(metrics,OUT/'legacy.csv');save(points,OUT/'breakeven.csv')
    print(len(flips),'reversals',Counter((x['pattern'],x['old_gap']>0) for x in flips),median(x['penalty'] for x in flips),'median %')
    print('Profiles with reversals',len({tuple(list(x.values())[:7]) for x in flips}))
    for x in metrics:
        if x['policy']=='alternating' and x['method'] in ('full','cpu','one_trace','pair','ols'):print(*x.values())
    return flips,metrics,points
if __name__=='__main__':legacy()
