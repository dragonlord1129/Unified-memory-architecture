"""Additional alternating-traffic challenge and independently verified switch probes."""
from analyze import load,write
from protocol import GAPS,PACES,GRID,predict
from run import sweep,OUT,KEY
import csv
ALT=[('affine',64,4,1),('quad',96,4,1),('stencil',96,4,2),
     ('fir',128,4,4),('mix',128,4,3),('mat',256,2,24)]
def gen():
    for k,n,j,b in ALT:
        for g in GAPS:
            for m,d in [(0,0),(1,0),(2,0),(2,5)]:
                for r in (1,2,3,4,5,8,13,22,33,48,65,94):
                    yield k,n,j,r,b,'alternate',m,g,d

def stress():
    data={}
    for x in csv.DictReader((OUT/'alternate.csv').open()):
        v={k:(s if k in ('kernel','pattern') else int(s)) for k,s in x.items()}
        data[tuple(v[k] for k in KEY)]=v
    assert set(data)==set(gen())
    rows=[]
    for k,n,j,b in ALT:
        for g in GAPS:
            for d in PACES:
                for r in (5,8,13,22,33,48,65,94):
                    def get(m,z):return data[k,n,j,z,b,'alternate',m,g,d if m==2 else 0]
                    t=[get(m,r)['cycles'] for m in range(3)]
                    for method in ('period','parity','ols','two12','two23','pair','slope24'):
                        def pred(m):
                            if method=='pair':
                                a=3 if r%2 else 4
                                return get(m,a)['cycles']+((r-a)//2)*get(m,4)['period']
                            if method=='slope24':
                                return get(m,4)['cycles']+(r-4)*(get(m,4)['cycles']-get(m,2)['cycles'])/2
                            return predict(method,j,r,lambda h,z:get(m,z))
                        y=[pred(m) for m in range(3)]
                        pick=min(range(3),key=y.__getitem__)
                        rows.append(dict(kernel=k,blocks=b,gap=g,pace=d,reuse=r,method=method,
                            loss=t[pick]-min(t),pick=pick,win=t.index(min(t)),
                            max_time_error=max(abs(a-c) for a,c in zip(y,t)),
                            gap_error=sum(abs(y[m]-y[0]-t[m]+t[0]) for m in (1,2))/2,
                            **{f't{i}':v for i,v in enumerate(t)},**{f'p{i}':v for i,v in enumerate(y)}))
    write('stress.csv',rows)
    for method in sorted(set(x['method'] for x in rows)):
        q=[x for x in rows if x['method']==method]
        print(method,len(q),sum(x['loss']==0 for x in q),sum(x['loss'] for x in q),
              max(x['max_time_error'] for x in q),sum(x['gap_error'] for x in q)/len(q))
if __name__=='__main__':
    sweep(gen(),OUT/'alternate.csv')
    stress()
