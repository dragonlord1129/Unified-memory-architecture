"""Stage the three matching overlay pairs and a rerunnable KD240 notebook."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = ROOT / 'build/pynq/kd240'
out = Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=False)
expected = {}
with (ROOT/'results/stream/runs.csv').open() as f:
    for row in csv.DictReader(f):
        if [row[k] for k in ('kernel','size','jobs','reuse','blocks')] == ['fir','128','4','1','0']:
            fields = 'cycles gpu dma simultaneous words checked total'.split()
            names = 'cycles gpu_cycles dma_cycles overlap_cycles dma_words count total'.split()
            expected[row['mode']] = {k:int(row[v]) for k,v in zip(names,fields)}
for mode in ('uma','serial','overlap'):
    src = Path((BUILD/('latest-success' if mode=='uma' else 'latest-'+mode)).read_text().strip())
    print(mode, src)
    if 'All user specified timing constraints are met.' not in (src/'timing.rpt').read_text():
        raise RuntimeError(f'{mode} timing failed')
    for name in ['cpu.hex','gpu.hex','gold.hex']:
        if (src/name).read_bytes() != (ROOT/f'build/stream/demo/{mode}-1'/name).read_bytes():
            raise RuntimeError(f'Wrong firmware for {mode}')
        if mode != 'uma' and name != 'cpu.hex' and (out/name).read_bytes() != (src/name).read_bytes():
            raise RuntimeError(f'Inconsistent {name}')
        shutil.copyfile(src/name, out/(mode+'_cpu.hex' if name=='cpu.hex' else name))
    for ext in ['bit','hwh']:
        shutil.copyfile(src/('uma.'+ext), out/(mode+'.'+ext))
for name in ['benchmark.py','compare.py','execute_comparison.py']:
    shutil.copyfile((HERE.parent if name=='benchmark.py' else HERE)/name, out/name)
files = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir())}
(out/'manifest.json').write_text(json.dumps(dict(files=files,expected=expected),indent=2)+'\n')
cells = [dict(cell_type='markdown',metadata={},source=
    '# KD240 · FIR-128 hardware comparison\nFour independent jobs, one launch each. Run the cell below to program serial DMA, overlapping DMA and Global UMA sequentially, leaving UMA loaded. Each design runs three times in this kernel. The timer excludes initialization, result reads and Python.'),
    dict(cell_type='code',metadata={},execution_count=None,outputs=[],source=
    'from compare import compare, summary\nresults = compare()\nsummary(results)'),
    dict(cell_type='markdown',metadata={},source=
    'Each run checks 512 outputs against the FIR formula and gold.hex. Both busy counts simultaneous GPU and DMA cycles. Total cycles includes initialization and CPU readback. Each execution saves a new capture with the raw samples.')]
nb=dict(nbformat=4,nbformat_minor=4,metadata=dict(kernelspec=dict(name='python3',language='python',display_name='Python 3 (ipykernel)')),cells=cells)
(out/'FIR_Comparison.ipynb').write_text(json.dumps(nb,indent=2))
