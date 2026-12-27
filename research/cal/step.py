"""Negative control: the ninth launch enters an unseen sustained load regime."""
from stress import ALT
from analyze import *
from run import sweep
def gen():
    for k,n,j,b in ALT:
        for g in GAPS:
            for m,d in ((0,0),(1,0),(2,0),(2,5)):
                for r in (3,4,7,12,21,48,65):
                    yield k,n,j,r,b,'step',m,g,d
def evaluate():
    data={}
    for x in csv.DictReader((OUT/'step.csv').open()):
        v={k:(s if k in ('kernel','pattern') else int(s)) for k,s in x.items()}
        data[tuple(v[k] for k in KEY)]=v
    assert set(data)==set(gen())
    out=[]
    for k,n,j,b in ALT:
        for g in GAPS:
            for d in PACES:
                for r in (7,12,21,48,65):
                    def get(m,z):return data[k,n,j,z,b,'step',m,g,d if m==2 else 0]
                    t=[get(m,r)['cycles'] for m in range(3)]
                    a=3 if r%2 else 4
                    est=[get(m,a)['cycles']+((r-a)//2)*get(m,4)['period'] for m in range(3)]
                    pick=min(range(3),key=est.__getitem__)
                    out.append(dict(kernel=k,gap=g,pace=d,reuse=r,pick=pick,win=t.index(min(t)),loss=t[pick]-min(t),
                        max_time_error=max(abs(a-c) for a,c in zip(est,t)),
                        **{f't{i}':v for i,v in enumerate(t)},**{f'p{i}':v for i,v in enumerate(est)}))
    write('failure.csv',out)
    for changed in (False,True):
        q=[x for x in out if (x['reuse']>=9)==changed]
        print(changed,len(q),sum(x['loss']==0 for x in q),sum(x['loss'] for x in q),max(x['max_time_error'] for x in q))
if __name__=='__main__':
    sweep(gen(),OUT/'step.csv');evaluate()
