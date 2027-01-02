"""Fill all gaps in the 9-93 three-phase grid. Score unseen counts separately.
A boundary is a change in the fastest memory family between adjacent integers.
Record exact ties separately. Only the original short anchors may be used.
"""
from pathlib import Path
import sys,csv,io
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v5'))
from wall_periodic import profile_data,key,load,run

L,profiles,old,archive=profile_data('triple')
out=run.OUT.parent/'v10'
grid=range(9,94)
added=sorted(set(grid)-set(old))
cases=sorted({key(p,r,m) for p in profiles for r in added for m in range(3)})
assert len(added)==76 and len(cases)==7296 and not set(cases).intersection(archive)
if '--run' in sys.argv:
    tmp=run.BUILD.parent/'v10'/'dense.csv'
    tmp.parent.mkdir(exist_ok=True,parents=True)
    run.sweep(cases,tmp)
    if '--save' in sys.argv:(out/'dense.csv').write_text(tmp.read_text())
    else:assert load(tmp)==load(out/'dense.csv')

from collections import Counter
new=load(out/'dense.csv')
assert set(new)==set(cases)
records=archive|new
csv_out=io.StringIO()
w=csv.writer(csv_out,lineterminator='\n')
w.writerow('kernel n jobs blocks pattern gap pace R new method measured_gap gap_numerator scale lost_cycles max_time_error_numerator'.split())
methods={'adjacent':(1,False),'cpu_pair':(3,False),'joint_pair':(6,False),
         'cpu_anchors':(3,True),'joint_anchors':(6,True)}
def gap(y):return y[2]-min(y[:2])
def switches(seq):
    # Count exact locations where the selected family switches. Shared wins ties.
    return {i for i in grid if i>9 and (seq[i]>=0)!=(seq[i-1]>=0)}

measured=Counter()
stats={m:Counter() for m in methods}
for p in profiles:
    def times(r):return [records[key(p,r,m)] for m in range(3)]
    actual={r:gap(times(r)) for r in grid}
    boundaries=switches(actual)
    measured['changes']+=len(boundaries)
    measured['crossing_profiles']+=bool(boundaries)
    measured['multiple']+=len(boundaries)>1
    measured['ties']+=sum(x==0 for x in actual.values())
    for name,(d,anchored) in methods.items():
        stats_m=stats[name]
        predictions={}
        for r in grid:
            q=3+(r-3)%d if anchored else 2
            z=[d*a+(r-q)*(v-u) for a,u,v in zip(times(q),times(2),times(2+d))]
            y=times(r)
            err=max(abs(a-d*b) for a,b in zip(z,y))
            loss=y[z.index(min(z))]-min(y)
            predictions[r]=gap(z)
            w.writerow([*p,r,int(r in added),name,actual[r],gap(z),d,loss,err])
            stats_m['misses']+=loss>0
            stats_m['new_misses']+=(loss>0 and r in added)
            stats_m['new_inexact']+=(err>0 and r in added)
            stats_m['new_max_loss_pct']=max(stats_m['new_max_loss_pct'],100*loss/min(y) if r in added else 0)
            stats_m['max_error']=max(stats_m['max_error'],err/d)
        predicted=switches(predictions)
        stats_m['boundary_matches']+=len(predicted & boundaries)
        stats_m['spurious']+=len(predicted-boundaries)
        stats_m['different_sets']+=predicted!=boundaries
print(measured)
for m,v in stats.items():print(m,dict(v))
dest=out/'dense_scores.csv'
if '--save' in sys.argv:dest.write_text(csv_out.getvalue())
else:assert dest.read_text()==csv_out.getvalue()
