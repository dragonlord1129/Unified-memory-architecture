"""Run the fixed-priority validation in a temporary build. Usage: python3 -B research/cal/v5/priority.py /path/to/repository result.csv"""
import sys,csv,subprocess,os,tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
HERE=Path(__file__).resolve().parents[3]/'results/cal'
def cases():
    for name in ('alternate','triple'):
        for row in csv.DictReader((HERE/'rtl'/(name+'.csv')).open()):
            yield tuple(row[k] if k in ('kernel','pattern') else int(row[k]) for k in 'kernel n jobs reuse blocks pattern mode gap pace'.split())
def main():
    root=Path(sys.argv[1]).resolve()
    output=Path(sys.argv[2]).resolve()
    sys.path.insert(0,str(root/'research/cal'))
    import run
    work=list(cases())
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        run.BUILD=base
        source=root/'rtl/shared_sram.sv'
        before='if (cpu_fire ^ gpu_fire) prefer_gpu <= cpu_fire;'
        assert source.read_text().count(before)==1
        patched=base/'shared_sram.sv'
        patched.write_text(source.read_text().replace(before,"if (WORDS == 4096) prefer_gpu <= 1'b0; else " + before))
        files=[str(patched if p==source else p) for glob in ('rtl/*.sv','rtl/cpu/*.v','rtl/gpu/*.v','rtl/gpu/*.sv') for p in sorted(root.glob(glob))]
        def build(cfg):
            m,g,d=cfg
            cmd=['verilator','--binary','--timing','-j','2','-Wno-fatal','--top-module','cal_tb',f'-GMODE={m}',f'-GGAP={g}',f'-GPACE={d}','--Mdir',str(base/f'{m}-{g}-{d}'),*files,str(root/'research/cal/cal_tb.sv')]
            p=subprocess.run(cmd,capture_output=True,text=True,cwd=base)
            if p.returncode:raise RuntimeError(p.stdout[-1200:]+p.stderr[-1200:])
            print('built',cfg,flush=True)
        with ThreadPoolExecutor(4) as workers:
            list(workers.map(build,sorted({t[-3:] for t in work})))
        run.sweep(work,output)
if __name__=='__main__':main()
