"""Independent expectations from static-policy simulations, including all 512 words."""
from overlay import *
name=sys.argv[1]
dst=ROOT/'build/v5'/name
d=Path((dst/'stage').read_text().strip())
if not d.exists():d=dst/'inputs' if (dst/'inputs').exists() else dst/'regenerated'
cfg=json.loads((d/'design.json').read_text())
out=ROOT/'results/cal/v5'
if name=='matrix':
    src=[out.parent/'rtl/alternate.csv',out/'priority.csv']
else:
    src=[out/'targets.csv',out/'priority_app.csv']
rows=[list(csv.DictReader(x.open())) for x in src]
for split in (0,1):
    for i,(k,n,j,r,b,p) in enumerate(cfg['cases']):
        for pol in range(1 if split else 4):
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
