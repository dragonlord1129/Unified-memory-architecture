"""Descending integer-MHz sweep, skipping points that fail static timing."""
import csv
import os
from pathlib import Path
import subprocess
import sys
from math import ceil
from check_timing import slacks

src = Path(__file__).resolve().parent
root = src.parents[1]
dcp = root/'results/timing/precise/routed.dcp'
out = dcp.parent/'sweep'
out.mkdir(exist_ok=True)
high, low = map(int, sys.argv[1:])
if not 25 <= low <= high <= 250:
    raise SystemExit('Require 25 <= LOW <= HIGH <= 250 MHz')
points = [ceil(500000/f) for f in range(high, low-1, -1)]
subprocess.run(['vivado', '-mode', 'batch', '-source', src/'sweep_sdf.tcl',
                '-tclargs', dcp, *map(str, points)], cwd=out, check=True)
with (out/'sweep.csv').open('w') as stream:
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['actual_mhz', 'wns', 'whs', 'wpws', 'sdf'])
    reuse = False
    for half in points:
        metrics = slacks(out/f'timing_{half}.rpt')
        status = 'STA_FAIL'
        if min(metrics) >= 0:
            with (out/f'gate_{half}.log').open('w') as log:
                proc = subprocess.run(['bash', src/'gate.sh'], cwd=root,
                    env=dict(os.environ, DCP=str(dcp), HALF_PS=str(half),
                             REUSE_SNAPSHOT=str(int(reuse))),
                    stdout=log, stderr=subprocess.STDOUT)
            reuse = True
            text = (out/f'gate_{half}.log').read_text()
            if not proc.returncode:
                status = 'PASS'
            elif 'violation detected' in text:
                status = 'VIOLATION'
            elif 'Last marker was' in text or 'Incorrect completion' in text:
                status = 'READBACK_FAIL'
            else:
                raise SystemExit(f'Inspect {log.name} before continuing')
        writer.writerow([500000/half, *metrics, status])
        stream.flush()
        if status == 'PASS':
            print('Highest passing sampled MHz', 500000/half)
            break
    else:
        raise SystemExit('No verified point in requested range')
