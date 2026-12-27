"""Extend a copy of the board notebook, preserving its original baseline."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = ROOT/'build/pynq/kd240'
base, out = map(Path,sys.argv[1:3])
out.mkdir(exist_ok=False)
nb_path = 'FIR_Comparison.ipynb'
for p in base.iterdir():
    if p.is_file() and p.name != nb_path:
        shutil.copyfile(p,out/p.name)
shutil.copyfile(HERE/'crossover.py',out/'crossover.py')
spec = dict(files={}, calibration={}, rtl={})
for kind in ['runs','boundary']:
    with (ROOT/f'results/stream/{kind}.csv').open() as f:
        for row in csv.DictReader(f):
            if [row[k] for k in ('kernel','size','blocks')] != ['fir','128','6']:
                continue
            m,j,r = row['mode'],int(row['jobs']),int(row['reuse'])
            if m not in ('uma','overlap'):
                continue
            if kind=='runs' and (j,r) in [(1,1),(1,2),(1,3),(4,1)]:
                spec['calibration'][f'{m}_{j}_{r}'] = int(row['cycles'])
            if kind=='boundary' and j==4 and r in (26,27):
                keys = 'cycles gpu_cycles dma_cycles overlap_cycles dma_words count total'.split()
                fields = 'cycles gpu dma simultaneous words checked total'.split()
                spec['rtl'][f'{m}_{r}'] = {k:int(row[v]) for k,v in zip(keys,fields)}
assert len(spec['calibration'])==8 and len(spec['rtl'])==4
for name in spec['rtl']:
    key = name.replace('_','-')
    src = Path((BUILD/('latest-'+key)).read_text().strip())
    assert 'All user specified timing constraints are met.' in (src/'timing.rpt').read_text()
    for f in ['cpu.hex','gpu.hex','gold.hex']:
        assert (src/f).read_bytes()==(ROOT/'build/stream/demo'/key/f).read_bytes()
        if f!='cpu.hex':
            assert (src/f).read_bytes()==(base/f).read_bytes()
    for f, dest in [('uma.bit',name+'.bit'),('uma.hwh',name+'.hwh'),('cpu.hex',name+'_cpu.hex')]:
        shutil.copyfile(src/f,out/dest)
for p in out.iterdir():
    if p.suffix in ('.bit','.hwh','.hex','.py'):
        spec['files'][p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
(out/'cross_manifest.json').write_text(json.dumps(spec,indent=2)+'\n')
nb=json.loads((base/nb_path).read_text())
cells=nb['cells']
assert len(cells)==4 and cells[2]['cell_type']=='code'
cells[0]['source'] = '# KD240 · FIR-128 hardware comparison\n\nRun the sections in order. The baseline uses one launch per job. The crossover uses 26 and 27 launches with concurrent CPU checksums. Running all cells reprograms the FPGA and restores the single-launch UMA overlay at the end.'
cells[2]['source'] = '# 1 · Single-launch baseline\nfrom compare import compare, summary\nbaseline = compare()\nsummary(baseline)'
cells[3]['source'] = '**How to read the baseline.** Each of the three architectures runs four jobs with no concurrent checksum. Each run verifies 512 final outputs. Both busy counts cycles in which DMA and GPU work concurrently. Total cycles includes RISC-V initialization and readback. The benchmark interval excludes both, as well as Python and programming time.'
def section(code, text):
    cells.extend([dict(cell_type='code',metadata={},source=code,execution_count=None,outputs=[]),
                  dict(cell_type='markdown',metadata={},source=text)])

section('''# 2 · Predict before measuring
import json, os
from pathlib import Path
from crossover import prepare, measure_pair, compare_counts, restore
experiment = prepare()
assert baseline['pid'] == experiment['pid']
cal = json.loads(Path('cross_manifest.json').read_text())['calibration']
def predict(mode, n):
    first = cal[f'{mode}_1_2'] - cal[f'{mode}_1_1']
    extra = cal[f'{mode}_1_3'] - cal[f'{mode}_1_2']
    return cal[f'{mode}_4_1'] + 4*(first + (n-2)*extra)
predicted = {(n,m): predict(m,n) for n in (26,27) for m in ('uma','overlap')}
for n in (26,27):
    u, d = predicted[n,'uma'], predicted[n,'overlap']
    print(f'{n} launches/job   UMA {u:,}   DMA {d:,}   gap {d-u:+d} cycles')''',
'''**Prediction method.** The model uses archived short RTL runs with six 16-word checksum blocks per GPU launch. It adds the cost of resident launches to the four-job starting cost. The first extra launch and later launches are calibrated separately from one-job runs. The gap is overlapping DMA minus UMA, so a positive gap favors UMA. This workload has 96 CPU reads per launch and differs from the baseline above.''')
for n in (26,27):
    section(f'''# {n-23} · Measure {n} launches per job
measure_pair(experiment, {n})''',
    f'''**{n} launches per job.** Each batch contains {n*4} GPU launches across four independent jobs. This section loads Global UMA and then overlapping DMA, with three runs of each. The CPU checks its concurrent reduction. The host checks all 512 final words per run against the FIR formula and gold.hex. Cycles span firmware markers 1 to 2, excluding result capture. The raw measurements are saved before comparison.''')
section('''# 5 · Compare predicted, simulated and measured cycles
observed = compare_counts(experiment, predicted)
print("Capture file", experiment['capture'])''',
'''**Comparison.** Model cycles come from the short calibration runs. RTL cycles come from separate boundary simulations. KD240 cycles come from the AXI hardware counter. The difference column is measured minus predicted cycles. The last column also checks GPU busy time, DMA activity, concurrent cycles, transferred words, result count and total cycles.''')
section('''# 6 · Locate the crossover
import matplotlib.pyplot as plt
def gap(table,n):
    return table[n,'overlap'] - table[n,'uma']
xs = [26,27]
ys = [gap(observed,n) for n in xs]
fig,ax = plt.subplots(figsize=(8,3.3))
ax.axhline(0,color='#617284',lw=1)
ax.bar(xs,ys,width=.42,color=['#007e72' if y>0 else '#335fbe' for y in ys],label='KD240')
ax.scatter(xs,[gap(predicted,n) for n in xs],s=76,color='#182d43',marker='D',label='Prediction',zorder=3)
for n,y in zip(xs,ys):
    winner = 'UMA' if y>0 else 'DMA' if y<0 else 'Tie'
    ax.text(n,y+(7 if y>0 else -7),f'{winner}  {abs(y)} cycles',ha='center',va='center')
    print(f'{n} launches/job   model {gap(predicted,n):+d}   hardware {y:+d} cycles')
ax.set(xticks=xs, xlabel='Launches per job', ylabel='DMA minus UMA (cycles)',ylim=(-60,60),xlim=(25.45,27.55))
ax.legend(loc='upper right',frameon=False)
fig.tight_layout()
plt.show()
print('Crossover verified' if ys[0]>0>ys[1] else 'Expected sign change absent')''',
'''**Reading the chart.** Above zero, UMA finishes first. Below zero, overlapping DMA finishes first. The model gives Δ(R) = 1,739 − 68(R − 1) cycles. A sign change at these adjacent launch counts tests the predicted boundary for this FIR workload. It does not establish the same boundary for other kernels or polling-only firmware.''')
section('''# 7 · Restore the baseline overlay
restore()''',
'''**Board state.** The single-launch Global UMA overlay is loaded again at the nominal 100 MHz clock. The measurement files and notebook outputs remain available for review.''')
for c in cells:
    if c['cell_type']=='code':
        compile(c['source'],nb_path,'exec')
(out/nb_path).write_text(json.dumps(nb,indent=2))
