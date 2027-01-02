"""Post hoc check. One OLS line per design on the exact seven joint anchors."""
from collections import Counter
from pathlib import Path
import sys, csv, io
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v5'))
from wall_periodic import profile_data,key,load,run

out=run.OUT.parent/'v10'
L,profiles,old,archive=profile_data('triple')
data=archive|load(out/'dense.csv')
# For 2..8, mean x=5 and centered sum of squares=28. Scale predictions
# by 28 so that exact ties preserve the published G,P,D order.
buf=io.StringIO()
w=csv.writer(buf,lineterminator='\n')
w.writerow('kernel n jobs blocks pattern gap pace R measured_gap ols_gap_times_28 lost_cycles boundary predicted_boundary'.split())
counts=Counter()
for p in profiles:
    fits=[]
    for m in range(3):
        anchor=[archive[key(p,i,m)] for i in range(2,9)]
        fits.append((4*sum(anchor),sum((i-5)*t for i,t in enumerate(anchor,2))))
    def gap(y):return y[2]-min(y[:2])
    for r in range(9,94):
        y=[data[key(p,r,m)] for m in range(3)]
        z=[a+(r-5)*b for a,b in fits]
        loss=y[z.index(min(z))]-min(y)
        switch=r>9 and (gap(y)>=0)!=last
        estimated=r>9 and (gap(z)>=0)!=last_est
        last,last_est=gap(y)>=0,gap(z)>=0
        counts['cases']+=1
        counts['misses']+=loss>0
        counts['hits']+=switch and estimated
        counts['spurious']+=estimated and not switch
        counts['actual']+=switch
        w.writerow([*p,r,gap(y),gap(z),loss,int(switch),int(estimated)])
assert counts==dict(cases=4080,misses=18,hits=19,spurious=17,actual=36)
print('OLS 2-8',dict(counts))
dest=out/'equal_budget.csv'
if '--save' in sys.argv:dest.write_text(buf.getvalue())
else:assert dest.read_text()==buf.getvalue()
