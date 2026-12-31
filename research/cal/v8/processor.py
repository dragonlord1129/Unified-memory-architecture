"""Serial firmware processor on all eight archived service settings.
Compare precise sharing and DMA with identical firmware and testbench checks.
"""
import sys,os,csv,shutil,tempfile,subprocess
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
import run
from workload import ROOT
dest=ROOT/'results/cal/v8/processor.csv'
run.BUILD=ROOT/'build/v8/processor'
def load(path):
    with path.open() as src:
        return {tuple(x[k] if k in ('kernel','pattern') else int(x[k]) for k in run.KEY):int(x['cycles']) for x in csv.DictReader(src) if x['mode']!='0'}
data=load(run.OUT/'alternate.csv')|load(run.OUT/'triple.csv')
if '--run' in sys.argv:
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        shutil.copytree(ROOT/'rtl',base/'rtl')
        soc=base/'rtl/uma_soc.sv'
        assert soc.read_text().count('pipeline_top #')==1
        soc.write_text(soc.read_text().replace('pipeline_top #','serial_cpu #'))
        shutil.copy(here/'serial_cpu.sv',base/'rtl')
        shutil.copy(here.parent/'cal_tb.sv',base)
        for m,g,d in sorted({x[-3:] for x in data}):
            folder=run.BUILD/f'{m}-{g}-{d}'
            folder.mkdir(parents=True,exist_ok=True)
            with (folder/'build.log').open('w') as log:
                subprocess.run(['bash','-c',f'verilator --binary --timing -j 2 -Wno-fatal --top-module cal_tb -GMODE={m} -GGAP={g} -GPACE={d} --Mdir obj{m}{g}{d} rtl/*.sv rtl/{{cpu,gpu}}/*.v rtl/gpu/*.sv cal_tb.sv'],cwd=base,stdout=log,stderr=subprocess.STDOUT,check=True)
            shutil.copy(base/f'obj{m}{g}{d}/Vcal_tb',folder)
    run.sweep(data,dest)
a=load(dest)
assert a.keys()==data.keys() and load(dest.parent/'serial.csv').items()<=a.items()
for method in ['adjacent','cpu','matched']:
    rows=[]
    for k,n,j,r,b,s,m,g,d in a:
        L=2 if s=='alternate' else 6
        if m!=2 or r<=L+2:continue
        def t(q,src=a):return [src[k,n,j,q,b,s,x,g,d if x==2 else 0] for x in (1,2)]
        if method=='adjacent':L=1
        if method=='cpu' and L==6:L=3
        q=3+(r-3)%L
        y=[x+(r-q)//L*(z-u) for x,z,u in zip(t(q),t(2+L),t(2))]
        v=t(r)
        loss=v[y.index(min(y))]-min(v)
        if method=="cpu" and loss:print("CPU-period miss",k,n,j,r,b,s,g,d,y,v)
        old=t(r,data)
        rows.append([loss>0,100*loss/min(v),max(abs(c-h) for c,h in zip(y,v)),v[0]>v[1],(v[0]-v[1])*(old[0]-old[1])<0])
    assert len(rows)==816
    print(method,'misses, worst %, max error, DMA wins, reversals',*[fn(col) for fn,col in zip([sum,max,max,sum,sum],zip(*rows))])
