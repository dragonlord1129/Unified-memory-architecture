"""Independent accounting checks and a counter-free matched-phase comparator."""
from pathlib import Path
import csv,statistics
from protocol import TEST,GRID,GAPS,PACES
from stress import ALT
from phase import PROFILES,LONG
from run import OUT,KEY
from analyze import write
def read(name):
    with (OUT/(name+'.csv')).open() as f:return list(csv.DictReader(f))
def audit():
    runs=stores=reads=0
    for name in ('dependent','alternate','triple','step','additional'):
        a=read(name)
        for x in a:
            d={k:int(v) for k,v in x.items() if k not in ('kernel','pattern')}
            j,r,n=d['jobs'],d['reuse'],d['n']
            assert d['checked']==j*n and d['intervals']==j*max(0,r-2)
            assert d['shortest']*d['intervals']<=d['period']<=d['longest']*d['intervals']
            assert d['simultaneous']<=min(d['gpu'],d['dma']) and d['total']>=d['cycles']
            if d['mode']!=2:assert d['words']==d['dma']==0
            else:assert d['words']==j*(2*n+(n if x['kernel'] in ('quad','mat','affine') else 16))
            if d['mode']==0:assert d['joint']==0
            runs+=1;stores+=n*j*r;reads+=n*j
    print('RTL runs',runs,'GPU stores',stores,'CPU reads',reads)
    for name in ('stress','decisions','phases','failure'):
        for x in read(name):
            t=[int(x[f't{i}']) for i in range(3)]
            assert t[int(x['pick'])]-min(t)==int(x['loss'])
            if x.get('p0'):
                y=[float(x[f'p{i}']) for i in range(3)]
                assert y[int(x['pick'])]==min(y)
    neighbors=read('boundary')
    for a,b in zip(neighbors[::2],neighbors[1::2]):
        assert int(a['reuse'])+1==int(b['reuse']) and int(a['observed'])>=0>int(b['observed'])
        for x in [a,b]:assert int(x['predicted'])==int(x['observed'])==int(x['dma_cycles'])-min(int(x['global_cycles']),int(x['precise_cycles']))
    print('Boundary pairs',len(neighbors)//2)
    # Recompute L consecutive resident intervals from the L+2 trace. Compare
    # to a totals-only estimate from T(L+2)-T(2) and to a one-trace estimate.
    out=[]
    for file,profiles,grid,L in [('dependent',TEST,GRID,1),('alternate',[(*v,'alternate') for v in ALT],(5,8,13,22,33,48,65,94),2),('triple',[(*v,'triple') for v in PROFILES],LONG,6)]:
        data={tuple(str(x[z]) for z in KEY):x for x in read(file)}
        for k,n,j,b,p in profiles:
            for gap in GAPS:
                for pace in PACES:
                    def get(m,z,field='cycles'):
                        return int(data[tuple(map(str,(k,n,j,z,b,p,m,gap,pace if m==2 else 0)))][field])
                    for how in ('trace','totals','single'):
                        pts=set(range(3,L+3))
                        if how=='totals':pts.add(2)
                        if how=='single':pts={3}
                        cost=sum(get(m,z,'total') for m in range(3) for z in pts)
                        for r in grid:
                            t=[get(m,r) for m in range(3)]
                            def estimate(m):
                                if how=='single':return get(m,3)+(r-3)*get(m,3,'period')
                                z=L+2-(L+2-r)%L
                                delta=get(m,L+2,'period') if how=='trace' else get(m,L+2)-get(m,2)
                                return get(m,z)+(r-z)//L*delta
                            y=[estimate(m) for m in range(3)]
                            pick=min(range(3),key=y.__getitem__)
                            out.append(dict(suite=file,kernel=k,n=n,blocks=b,gap=gap,pace=pace,method=how,reuse=r,
                                cal_total=cost,loss=t[pick]-min(t),maxerr=max(abs(u-v) for u,v in zip(t,y)),
                                mae=sum(abs(y[i]-y[0]-t[i]+t[0]) for i in (1,2))/2))
    write('cost.csv',out)
    for name in ('dependent','alternate','triple'):
        for how in ('trace','totals','single'):
            a=[x for x in out if x['suite']==name and x['method']==how]
            print(name,how,len(a),sum(x['loss']==0 for x in a),sum(x['loss'] for x in a),statistics.median(x['cal_total'] for x in a),max(x['maxerr'] for x in a),statistics.mean(x['mae'] for x in a))
if __name__=='__main__':audit()
