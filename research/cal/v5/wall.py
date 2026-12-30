"""Measure equivalent end-to-end offline selection sweeps on the same compiled simulators."""
from odd import OUT, PROFILES, TARGETS, METHODS, cases, run, read, forecasts, get, verify
import csv
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

fixed = [p for p in PROFILES if p[3]=="stride"]
paths = ("odd", "odd_exact", "i3", "direct")


def once(method, path):
    start = time.perf_counter_ns()
    grid = cases(TARGETS if method=="direct" else METHODS[method],fixed)
    run.sweep(grid,path)
    data = read(path)
    if method=="direct":
        ranks=[]
        for p in fixed:
            for r in TARGETS:
                y=[get(data,p,r,m)[0] for m in range(3)]
                ranks.append(y.index(min(y)))
    else:
        ranks=[a[-1] for a in forecasts(data,fixed,[method])]
    seconds=(time.perf_counter_ns()-start)/1e9
    assert len(ranks)==378 and len(data)==len(grid)
    baseline=read(OUT/("targets.csv" if method=="direct" else "calibration.csv"))
    assert all(baseline[key]==value for key,value in data.items())
    return len(grid),seconds


def report(source):
    rows=list(csv.DictReader((source/"wall.csv").open()))
    assert len(rows)==5*len(paths)
    for method in paths:
        entries=[x for x in rows if x['method']==method]
        assert sorted(int(x['round']) for x in entries)==list(range(1,6))
        times=[float(x['seconds']) for x in entries]
        print(method,entries[0]['simulations'],*[round(f(times),4) for f in (min,statistics.median,max)])


if __name__=="__main__":
    verify()
    if len(sys.argv)==1:
        report(OUT)
    else:
        dest=Path(sys.argv[1])
        dest.mkdir(parents=True,exist_ok=False)
        os.environ['CAL_WORKERS']='6'
        spec=dict(cpu=next(x.split(':')[-1].strip() for x in Path('/proc/cpuinfo').read_text().splitlines()
                           if x.startswith('model name')),workers=6,python=platform.python_version(),
                  verilator=subprocess.check_output(['verilator','--version'],text=True).strip(),
                  scope="Fixed profiles only, precompiled. Includes fresh worker pool, firmware, oracle, process launch, RTL, verification, CSV I/O and ranking. Excludes post-timing archive comparison.")
        (dest/'machine.json').write_text(json.dumps(spec,indent=2)+'\n')
        rng=random.Random(1927)
        with tempfile.TemporaryDirectory() as temp,(dest/'wall.csv').open('x',newline='') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(['round','position','method','simulations','seconds'])
            for i in range(5):
                order=list(paths)
                rng.shuffle(order)
                for j,method in enumerate(order):
                    n,elapsed=once(method,Path(temp)/'trial.csv')
                    w.writerow([i+1,j+1,method,n,elapsed])
                    f.flush()
                    print(i+1,method,elapsed,flush=True)
        report(dest)
