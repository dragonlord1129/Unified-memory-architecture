"""Probe both integer neighbors of the first predicted DMA win within 4..95."""
from analyze import *
from run import sweep
def probes(data):
    for k,n,j,b,p in TEST:
        for g in GAPS:
            for d in PACES:
                def row(m,z):return data[k,n,j,z,b,p,m,g,d if m==2 else 0]
                def est(r):
                    return [predict('parity',j,r,lambda h,z:row(m,z)) for m in range(3)]
                for r in range(4,96):
                    y=est(r)
                    if y[2]<min(y[:2]):
                        if r>4:
                            for z in (r-1,r):
                                yield (k,n,j,b,p,g,d,z),est(z)
                        break

def check(data):
    tests=list(probes(data))
    def key(case,m):
        k,n,j,b,p,g,d,z=case
        return k,n,j,z,b,p,m,g,d if m==2 else 0
    needed={key(case,m) for case,_ in tests for m in range(3)}-data.keys()
    sweep(needed,OUT/'additional.csv')
    for row in csv.DictReader((OUT/'additional.csv').open()):
        x={k:(v if k in ('pattern','kernel') else int(v)) for k,v in row.items()}
        data[tuple(x[k] for k in KEY)]=x
    rows=[]
    for case,est in tests:
        actual=[data[key(case,m)]['cycles'] for m in range(3)]
        rows.append(dict(zip('kernel n jobs blocks pattern gap pace reuse'.split(),case),
                         predicted=est[2]-min(est[:2]),observed=actual[2]-min(actual[:2]),
                         global_cycles=actual[0],precise_cycles=actual[1],dma_cycles=actual[2]))
    write('boundary.csv',rows)
    print(len(rows),'neighbor tests',sum(x['predicted']==x['observed'] for x in rows),'exact')
if __name__=='__main__':check(load())
