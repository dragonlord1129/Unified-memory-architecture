"""Independent expectations from static-policy simulations, including all 320 words."""
from overlay import *
name=sys.argv[1]
dst=ROOT/'build/v8'/name
d=Path((dst/'stage').read_text().strip())
if not d.exists():d=dst/'inputs' if (dst/'inputs').exists() else dst/'regenerated'
cfg=json.loads((d/'design.json').read_text())
sys.path.insert(0,str(CAL/'v5'))
import control
import odd
rows=[[odd.run.run((k,n,j,r,b,p,m,2,0)) for k,n,j,r,b,p in cfg['cases'] for m in (1,2)]]
for split in (0,1):
    for i,(k,n,j,r,b,p) in enumerate(cfg['cases']):
        for pol in range(1):
            m=2 if split else int(pol<2)
            cmd=26+i+64*pol
            x,=[a for a in rows[pol%2] if (a['kernel'],a['pattern'])==(k,p) and
                [int(a[z]) for z in ('n','jobs','blocks','mode','gap','pace','reuse')]==[n,j,b,m,cfg['gap'],cfg['pace'] if split else 0,r]]
            stats=[int(x[z]) for z in FIELDS]+[j*r,cfg['id']]
            final=[int(z,16) for z in (d/f'gold{26+i}.hex').read_text().split()]
            cfg['records'][f'{split}-{cmd}']=dict(reuse=r,stats=stats,expected=final)
            hexfile(d/f'stats{split}_{cmd}.hex',stats)
            print(name,split,cmd,stats[0])
(dst/'expected.json').write_text(json.dumps(cfg,indent=1))
