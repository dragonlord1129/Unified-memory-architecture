from protocol import *
from run import sweep,run,OUT
def cases():
    for k,n,j,b,p in DEV+TEST:
        for gap in GAPS:
            for m,d in ((0,0),(1,0),(2,0),(2,5)):
                pts={(j,r) for r in (1,2,3,*GRID)}
                for method in METHODS:
                    if method=='extrapolated' and j<4:continue
                    pts.update(points(method,j))
                for count,r in pts:
                    yield k,n,count,r,b,p,m,gap,d
if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    for m in range(3):
        run(('fir',64,2,3,1,'seq',m,0,0),negative=True)
    print('Three corrupted-oracle tests rejected',flush=True)
    sweep(cases(),OUT/'dependent.csv')
