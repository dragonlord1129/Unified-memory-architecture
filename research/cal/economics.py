"""Cost of evaluating the full target grid vs profiling all three candidates."""
from audit import *
def compare():
    rows=[]
    for name,profiles,grid in [
        ('dependent',TEST,GRID),
        ('alternate',[(*v,'alternate') for v in ALT],(5,8,13,22,33,48,65,94)),
        ('triple',[(*v,'triple') for v in PROFILES],LONG)]:
        q=[x for x in read('cost') if x['suite']==name and x['method']=='trace']
        d={tuple(a[z] for z in KEY):int(a['total']) for a in read(name)}
        ratios=[]
        for k,n,j,b,p in profiles:
            for g in GAPS:
                for pace in PACES:
                    full=sum(d[tuple(map(str,(k,n,j,r,b,p,m,g,pace if m==2 else 0)))]
                             for r in grid for m in range(3))
                    cal,={int(a['cal_total']) for a in q if
                          (a['kernel'],int(a['n']),int(a['blocks']),int(a['gap']),int(a['pace']))==(k,n,b,g,pace)}
                    ratios.append(full/cal)
                    rows.append(dict(suite=name,kernel=k,n=n,jobs=j,b=b,pattern=p,gap=g,pace=pace,
                                     grid_total=full,profile_total=cal,ratio=full/cal))
        print(name,'grid/profile min, median, max',min(ratios),statistics.median(ratios),max(ratios))
    write('economics.csv',rows)
if __name__=='__main__':compare()
