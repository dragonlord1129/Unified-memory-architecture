"""Read-only cross-check of board archives. Does not open any FPGA device."""
import sys,csv,json,hashlib
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'kd240'))
from release import verify_reports
root=here.parents[2]/'results/cal/v8'
manifest=json.loads((root/'manifest.json').read_text())
rows=list(csv.DictReader((root/'implementation.csv').open()))
assert len(rows)==len(manifest)==3
targets=list(csv.DictReader((root/'targets.csv').open()))+list(csv.DictReader((root/'calibration.csv').open()))
for i,row in enumerate(rows):
    name=row['image']
    base=root/'routed'/name
    assert all(str(v)==row[k] for k,v in verify_reports(base).items())
    assert manifest[name][name+'.bit']==row['bit_sha256']
    src=(base/'expected.json').read_bytes()
    assert manifest[name][name+'.json']==hashlib.sha256(src).hexdigest()
    axi=json.loads((base/'axi.json').read_text())
    ref=json.loads(src)
    assert len(axi)==4 and ref['id']==0xCA800001+i
    for key,rec in ref['records'].items():
        mode=1+int(key.split('-')[0])
        t,=[int(x['cycles']) for x in targets if
           [int(x[k]) for k in ['n','blocks','gap','pace','mode','reuse']]==[80,2,2,0,mode,rec['reuse']]]
        assert t==rec['stats'][0]==axi[key] and len(rec['expected'])==320
    print(name,'verified timing, route and four independent AXI comparisons')
nb=json.loads((root/'KD240_Control_v8.ipynb').read_text())
assert not any(c.get('outputs') for c in nb['cells'])
assert repr(manifest) in ''.join(nb['cells'][2]['source'])
