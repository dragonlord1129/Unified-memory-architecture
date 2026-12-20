"""Compile each architecture once and run matched boot-to-readback RTL tests."""
import csv
import subprocess
from pathlib import Path
import argparse
import tempfile
from firmware import ROOT, cpu, gpu, oracle, layout

CASES=[('add',n) for n in (*range(1,18),32,64,128,256,512)]+[
    ('dot',16),('mat4',4),('mat16',16),('fir',512),('xcorr',512),('stride',512)]
FIELDS='cycles checked active_lanes lane_slots busy_cycles store_words store_lines cpu_wait gpu_wait cpu_lost_grant gpu_lost_grant copy_words'.split()
MODES=('uma','split','scalar')


def images(folder,k,n,mode):
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'cpu.hex').write_text(cpu(k,n,mode))
    (folder/'gpu.hex').write_text(gpu(k,n))
    (folder/'gold.hex').write_text(''.join(f'{x:08x}\n' for x in oracle(k,n)))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build',type=Path,default=ROOT/'build/research')
    ap.add_argument('--results',type=Path,default=ROOT/'build/research/cycles.csv')
    args=ap.parse_args()
    build=args.build.resolve();build.mkdir(parents=True,exist_ok=True)
    temporary = tempfile.TemporaryDirectory(prefix='uma-verilator-') if ' ' in str(build) else None
    compile_dir = Path(temporary.name) if temporary else build
    records=[]
    for index,mode in enumerate(MODES):
        obj=compile_dir/f'obj_{mode}'
        with (build/f'compile_{mode}.log').open('w') as log:
            subprocess.run(['verilator','--binary','--timing','-j','2','--top-module','benchmark_tb',
                '-Wno-fatal',f'-GMODE={index}','--Mdir',obj.name,*sorted((ROOT/'rtl').rglob('*.v')),
                *sorted((ROOT/'rtl').rglob('*.sv')),ROOT/'research/benchmark_tb.sv'],cwd=compile_dir,stdout=log,stderr=subprocess.STDOUT,check=True)
        for k,n in CASES:
            folder=build/f'{k}{n}_{mode}';images(folder,k,n,mode);na,nb,nc=layout(k,n)
            result=subprocess.run([obj/'Vbenchmark_tb',f'+FIRST={na+nb}',f'+WORDS={len(oracle(k,n))}'],cwd=folder,
                                  stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
            (folder/'run.log').write_text(result.stdout)
            if result.returncode:raise RuntimeError(f'{folder}: {result.stdout}')
            values=next(s.split()[1:] for s in result.stdout.splitlines() if s.startswith('BENCH '))
            assert len(values)==len(FIELDS)
            records.append([k,n,mode,4*(na+nb+nc),*values])
            print(k,n,mode,values[0],flush=True)
    args.results.parent.mkdir(parents=True,exist_ok=True)
    with args.results.open('w') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(['kernel','size','mode','working_bytes',*FIELDS]);w.writerows(records)


if __name__=='__main__':main()
