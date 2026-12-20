"""Content-addressed RTL experiments with real CPU firmware and checked readback."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from bench import CASES, FIELDS
from firmware import ROOT, cpu, gpu, oracle, layout

MODES = ['uma','split','scalar','dma','conservative','precise']
EXTRA = 'dual conflicts eligible both_valid status_reads host_grants launches dma_busy dma_reads dma_writes'.split()
BUILD = ROOT/'build/bank_study'
SOURCES = sorted((ROOT/'rtl').rglob('*.v')) + sorted((ROOT/'rtl').rglob('*.sv')) + [HERE.parent/'benchmark_tb.sv']
VERSION = subprocess.check_output(['verilator','--version'],text=True).strip()

def digest(parts):
    h=hashlib.sha256()
    for part in parts:
        h.update(part); h.update(b'\0')
    return h.hexdigest()

def binary(mode):
    key=digest([mode.encode(),VERSION.encode(),*(p.read_bytes() for p in SOURCES)])
    exe=BUILD/(mode+'-'+key[:16])
    if not exe.exists():
        with tempfile.TemporaryDirectory() as temp, exe.with_suffix('.log').open('w') as log:
            subprocess.run(['verilator','--binary','--timing','-j','2','--top-module','benchmark_tb',
                '-Wno-fatal',f'-GMODE={MODES.index(mode)}',*SOURCES],cwd=temp,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=300)
            shutil.copy2(Path(temp)/'obj_dir/Vbenchmark_tb',exe)
    return exe

def experiments(group):
    sweep=CASES+[('reduce',16),('reduce',64)]+[('add',n) for n in (31,33,63,65)]
    if group in ('alignment','full'):
        sweep += [(f'stride_{step}',32) for step in (1,2,3,4,5,8,16,17,32)]
    for k,n in sweep:
        for mode in MODES:
            if k.startswith('stride_'):
                yield k,n,mode,'status',1,1,0,0
                continue
            policies=['status'] if mode=='scalar' else ['legacy','status']
            if group in ('baseline','full','ablation','dma','smoke'):
                for poll in policies:
                    if group=='smoke' and (k,n)!=('add',16):continue
                    if group=='dma' and mode not in ('dma','split'):continue
                    yield k,n,mode,poll,1,1,0,0
            if k in ('mat16','fir','xcorr','stride') and mode!='scalar':
                if group in ('ablation','polling'):
                    for poll in ('legacy','control','status'):
                        yield k,n,mode,poll,1,1,0,0
                if group in ('contention','full'):
                    for poll in ('control','read','write','mixed','useful'):
                        for intensity in ([1,4,16] if poll in ('read','write','mixed') else [1]):
                            for bank in ([0,7] if poll=='read' else [0]):
                                yield k,n,mode,poll,intensity,1,0,bank
                if group in ('reuse','full') and k!='stride':
                    for repeats in (1,2,4,8,16,32):
                        yield k,n,mode,'status',1,repeats,0,0
                if group in ('alignment','full'):
                    for offset in range(16):
                        yield k,n,mode,'read',1,1,offset,0

def run(case):
    k,n,mode,policy,traffic,reuse,offset,bank=case
    exe=binary(mode)
    program=cpu(k,n,mode,policy=policy,traffic=traffic,reuse=reuse,offset=offset,scratch_bank=bank)
    expected=oracle(k,n)
    images={'cpu.hex':program,'gpu.hex':gpu(k,n,offset),'gold.hex':''.join(f'{x:08x}\n' for x in expected)}
    key=digest([exe.name.encode(),str(case).encode(),*(v.encode() for v in images.values())])
    folder=BUILD/key
    folder.mkdir(exist_ok=True)
    record=folder/'record.json'
    if record.exists():return json.loads(record.read_text())
    for name,data in images.items():(folder/name).write_text(data)
    na,nb,nc=layout(k,n)
    proc=subprocess.run([exe,f'+FIRST={offset+na+nb}',f'+WORDS={len(expected)}'],cwd=folder,
                        capture_output=True,text=True,timeout=90)
    (folder/'run.log').write_text(proc.stdout+proc.stderr)
    if proc.returncode:raise RuntimeError(f'{case}: {folder}/run.log')
    row=dict(zip('kernel size mode policy traffic reuse offset bank'.split(),case))
    row.update(id=key,binary=exe.name,working_bytes=(na+nb+nc)*4)
    for tag,fields in [('BENCH',FIELDS),('STUDY',EXTRA),('TASKS',['checksum_cycle','gpu_finish_cycle']),('DETAIL','pre_marker to_launch detection post_marker read_lines read_words cpu_offered cpu_accepted overlap_conflicts dma_h2d dma_d2h'.split())]:
        line=next(l for l in proc.stdout.splitlines() if l.startswith(tag+' '))
        row.update(zip(fields,map(int,line.split()[1:]),strict=True))
    assert row['checked']==len(expected) and row['launches']==(0 if mode=='scalar' else reuse)
    if policy=='useful':
        assert 0 < row['checksum_cycle'] < row['cycles'] and 0 < row['gpu_finish_cycle'] < row['cycles']
    if mode=='dma':
        assert row['dma_reads']==row['dma_writes']==(2*n if k in ('dot','add') else na+nb+(nc if k.startswith('stride') else 0))+(n if k in ('add','dot') else nc)
    assert row['conflicts']<=row['eligible']<=row['both_valid']
    assert row['dual']<=row['eligible']-row['conflicts']
    record.write_text(json.dumps(row))
    return row

if __name__=='__main__':
    ap = argparse.ArgumentParser(description="Run all or a filtered subset of a verified experiment group.")
    ap.add_argument('group', choices='full baseline smoke polling dma contention ablation alignment reuse'.split())
    fields = 'kernel size mode policy traffic reuse offset bank'.split()
    for field in fields:
        ap.add_argument('--'+field, type=str if field in ('kernel','mode','policy') else int)
    ap.add_argument('--output', type=Path, help='CSV destination for the selected cases')
    args = ap.parse_args()
    BUILD.mkdir(parents=True, exist_ok=True)
    cases = [case for case in dict.fromkeys(experiments(args.group))
             if all(getattr(args,field) in (None,value) for field,value in zip(fields,case))]
    if not cases:
        ap.error('No matching experiment in this group. Use full to select from the complete manifest.')
    filtered = any(getattr(args,field) is not None for field in fields)
    output = args.output or (BUILD/'selection.csv' if filtered else HERE/'results'/(args.group+'.csv'))
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = [run(case) for case in cases]
    for row in rows:
        row["end_to_end"] = row["pre_marker"] + row["cycles"] + row["post_marker"]
    with output.open('w') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(f'{args.group}: {len(rows)} verified experiments in {output}')
