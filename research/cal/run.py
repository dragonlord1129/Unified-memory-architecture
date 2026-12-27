import csv,subprocess,sys,os
from tempfile import TemporaryDirectory
from concurrent.futures import ProcessPoolExecutor
from workload import ROOT,program
BUILD=ROOT/'build/cal'
OUT=ROOT/'results/cal/rtl'
KEY='kernel n jobs reuse blocks pattern mode gap pace'.split()
FIELDS='cycles total gpu dma simultaneous moved words checked cpu_wait gpu_wait joint cpu_mem gpu_mem resident_gpu resident_wait resident_cpu resident_joint period intervals shortest longest'.split()

def run(params,negative=False):
    k,n,j,r,b,pattern,m,g,d=params
    image,gpu,gold,pitch,span=program(k,n,j,r,b,m==2,pattern)
    if negative:gold[0]^=1
    with TemporaryDirectory(dir=BUILD) as tmp:
        from pathlib import Path
        folder=Path(tmp)
        for name,data in [('cpu',image),('gpu',gpu),('gold',''.join(f'{x:08x}\n' for x in gold))]:
            (folder/(name+'.hex')).write_text(data)
        cmd=[BUILD/f'{m}-{g}-{d}/Vcal_tb',f'+J={j}',f'+P={pitch}',f'+I={span}',f'+O={n}',f'+R={r}',f'+S={span}','+H=0']
        proc=subprocess.run(cmd,cwd=folder,capture_output=True,text=True,timeout=90)
    if negative:
        assert proc.returncode and 'bad intermediate GPU output' in proc.stdout+proc.stderr
        return
    if proc.returncode:raise RuntimeError((params,proc.stdout[-500:],proc.stderr[-500:]))
    stats=[int(v) for tag in ('RESULT','COUNTERS','PERIOD') for line in proc.stdout.splitlines()
           if line.startswith(tag+' ') for v in line.split()[1:]]
    row=dict(zip(KEY+FIELDS,(*params,*stats),strict=True))
    assert row['intervals']==j*max(0,r-2)
    assert row['checked']==j*n and (m!=0 or row['joint']==0)
    assert row['words']==(j*pitch if m==2 else 0)
    return row

def sweep(cases,out):
    cases=sorted(set(cases))
    with ProcessPoolExecutor(int(os.getenv('CAL_WORKERS','6'))) as pool, out.open('w') as f:
        w=csv.DictWriter(f,KEY+FIELDS);w.writeheader()
        for i,row in enumerate(pool.map(run,cases,chunksize=2),1):
            w.writerow(row)
            if i%100==0:print(i,len(cases),flush=True);f.flush()
    print(len(cases),'runs verified')
