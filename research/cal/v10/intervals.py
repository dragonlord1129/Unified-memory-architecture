"""Recover exact integer DMA-winning intervals per residue from calibration alone.
Interleave the arithmetic progressions, never using target times to set endpoints.
"""
from pathlib import Path
import csv, sys, io
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v5'))
from wall_periodic import profile_data,key,load,run

L,profiles,_,archive=profile_data('triple')
out=run.OUT.parent/'v10'
counts=range(9,94)

def intersect(lo,hi,a,b):
    """Intersect [lo, hi] with a+k*b<0. Strict inequality gives ties to sharing."""
    if b>0:hi=min(hi,(-1-a)//b)
    elif b<0:lo=max(lo,a//(-b)+1)
    elif a>=0:return None
    return (lo,hi) if lo<=hi else None

def schedule(profile):
    def t(q,m):
        assert 2<=q<=L+2
        return archive[key(profile,q,m)]
    def diff(q,m):
        return t(q,2)-t(q,m)
    for q in range(3,L+3):
        window=((counts.start-q+L-1)//L, (counts.stop-1-q)//L)
        for m in (0,1):
            window=intersect(*window,diff(q,m),diff(2+L,m)-diff(2,m))
            if not window:break
        yield q,window

def main():
    for a in range(-12,13):
        for b in range(-8,9):
            k=[i for i in range(-6,9) if a+i*b<0]
            assert intersect(-6,8,a,b)==((k[0],k[-1]) if k else None)
    decisions={p:list(schedule(p)) for p in profiles}
    truth=archive|load(out/'dense.csv')
    buf=io.StringIO()
    w=csv.writer(buf,lineterminator='\n')
    w.writerow('kernel n jobs blocks pattern gap pace anchor first_dma_R last_dma_R stride'.split())
    total=switches=0
    for p,intervals in decisions.items():
        dma=set()
        for q,bounds in intervals:
            if bounds:
                lo,hi=bounds
                dma.update(range(q+lo*L,q+hi*L+1,L))
            w.writerow([*p,q,q+lo*L if bounds else '',q+hi*L if bounds else '',L])
        observed=set()
        for r in counts:
            g,precise,d=[truth[key(p,r,m)] for m in (0,1,2)]
            assert d!=min(g,precise)
            if d<min(g,precise):observed.add(r)
        assert observed==dma
        total+=len(counts)
        switches+=sum((r in dma)!=((r-1) in dma) for r in counts[1:])
    assert (total,switches)==(4080,36)
    path=out/'intervals.csv'
    if '--save' in sys.argv:path.write_text(buf.getvalue())
    else:assert path.read_text()==buf.getvalue()
    print('Exact integer intervals verified on',total,'choices and',switches,'boundaries')
if __name__=='__main__':main()
