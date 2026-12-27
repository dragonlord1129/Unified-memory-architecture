"""Challenge with three CPU phases and two physical output buffers."""
from analyze import *
from run import sweep
PROFILES=[('stencil',112,5,2),('mix',80,5,2),('fir',96,4,3),
          ('mat',256,2,16),('quad',80,4,1),('affine',96,4,2)]
LONG=(9,10,11,12,13,14,31,62,93)
def gen():
    for k,n,j,b in PROFILES:
        for g in GAPS:
            for m,d in ((0,0),(1,0),(2,0),(2,5)):
                for r in (*range(2,9),*LONG):
                    yield k,n,j,r,b,'triple',m,g,d
def evaluate():
    data={}
    for x in csv.DictReader((OUT/'triple.csv').open()):
        v={k:(s if k in ('kernel','pattern') else int(s)) for k,s in x.items()}
        data[tuple(v[k] for k in KEY)]=v
    assert set(data)==set(gen())
    out=[]
    for k,n,j,b in PROFILES:
        for g in GAPS:
            for d in PACES:
                for r in LONG:
                    def get(m,z):
                        return data[k,n,j,z,b,'triple',m,g,d if m==2 else 0]
                    t=[get(m,r)['cycles'] for m in range(3)]
                    for length in (1,2,3,6):
                        anchor=length+2-(length+2-r)%length
                        est=[get(m,anchor)['cycles']+((r-anchor)//length)*get(m,length+2)['period'] for m in range(3)]
                        pick=min(range(3),key=est.__getitem__)
                        out.append(dict(kernel=k,n=n,jobs=j,blocks=b,gap=g,pace=d,reuse=r,L=length,
                            loss=t[pick]-min(t),pick=pick,win=t.index(min(t)),
                            max_time_error=max(abs(a-c) for a,c in zip(est,t)),
                            gap_error=sum(abs(est[m]-est[0]-t[m]+t[0]) for m in (1,2))/2,
                            **{f't{i}':v for i,v in enumerate(t)},**{f'p{i}':v for i,v in enumerate(est)}))
    write('phases.csv',out)
    for length in (1,2,3,6):
        q=[x for x in out if x['L']==length]
        print(length,len(q),sum(x['loss']==0 for x in q),sum(x['loss'] for x in q),
              max(x['max_time_error'] for x in q),mean(x['gap_error'] for x in q))
if __name__=='__main__':
    sweep(gen(),OUT/'triple.csv')
    evaluate()
