"""Replay identical timestamped CPU/GPU read streams through three real controllers."""
import csv
import itertools
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
root = here.parents[1]
rows = []
with TemporaryDirectory() as build:
    for mode, name in enumerate(('uma','conservative','precise')):
        exe = Path(build)/name
        subprocess.run(['iverilog','-g2012','-s','controller_traffic_tb',f'-Pcontroller_traffic_tb.MODE={mode}',
                        '-o',exe,root/'tests/controller_traffic_tb.sv',root/'rtl/shared_sram.sv'],check=True)
        for period, width, pattern in itertools.product((2,4,8,16),(1,4,16),range(4)):
            for seed in ((17,1729,8041) if pattern==3 else (17,)):
                proc = subprocess.run(['vvp',exe,f'+PERIOD={period}',f'+WIDTH={width}',f'+PATTERN={pattern}',f'+SEED={seed}'],
                                      text=True,capture_output=True,check=True,timeout=15)
                line = next(line for line in proc.stdout.splitlines() if line.startswith('TRAFFIC '))
                values = [int(v) for v in line.split()[1:]]
                assert values[1:3]==[512//period,256] and max(values[-2:])<=3
                rows.append([name,period,width,('same','opposite','sequential','random')[pattern],seed,*values])
with (here/'results/controller-traffic.csv').open('w') as f:
    writer=csv.writer(f)
    writer.writerow('mode cpu_period gpu_words pattern seed cycles cpu_reads gpu_reads both_valid dual cpu_wait gpu_wait max_cpu_wait max_gpu_wait'.split())
    writer.writerows(rows)
print(f'{len(rows)} checked fixed-arrival controller traces')
