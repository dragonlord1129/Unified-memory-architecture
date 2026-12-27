"""Check a completed KD240 notebook capture against archived simulations and calibration."""
import base64
import csv
import hashlib
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[3]
path = Path(sys.argv[1]).resolve()
report = json.loads(path.read_text())
folder = path.parent
sha = lambda f: hashlib.sha256((folder/f).read_bytes()).hexdigest()
assert report['manifest_sha256'] == sha('cross_manifest.json')
spec = json.loads((folder/'cross_manifest.json').read_text())
for file, digest in spec['files'].items():
    assert sha(file)==digest, file
assert 'KD240' in report['board']
oracle = [sum((i+1+17*j+t)*(j+2+t) for t in range(4)) for j in range(4) for i in range(128)]
assert [int(x,16) for x in (folder/'gold.hex').read_text().split()] == oracle
with (root/'results/stream/boundary.csv').open() as src:
    rtl = {(int(r['reuse']),r['mode']):r for r in csv.DictReader(src)
           if (r['kernel'],r['size'],r['jobs'],r['blocks'])==('fir','128','4','6')}
with (root/'results/stream/runs.csv').open() as src:
    calibration = {(int(r['jobs']), int(r['reuse']),r['mode']):int(r['cycles'])
                   for r in csv.DictReader(src)
                   if (r['kernel'],r['size'],r['blocks'])==('fir','128','6')}
output = []
keys = 'cycles gpu_cycles dma_cycles overlap_cycles dma_words count total'.split()
fields = 'cycles gpu dma simultaneous words checked total'.split()
for n in (26,27):
    values = {}
    for mode in ('uma','overlap'):
        tag = f'{mode}_{n}'
        case = report['cases'][tag]
        assert case['pid']==report['pid'] and case['bit_sha256']==sha(tag+'.bit')
        assert case['cpu_sha256']==sha(tag+'_cpu.hex')
        assert abs(case['frequency_mhz']-100)<0.01
        assert len(case['runs'])==3
        expected = dict(zip(keys,[int(rtl[n,mode][k]) for k in fields]))
        pred = calibration[4,1,mode]+4*(n-1)*(calibration[1,2,mode]-calibration[1,1,mode])
        for i,r in enumerate(case['runs'],1):
            assert r['frequency_mhz']==case['frequency_mhz'] and r['status']==2
            assert r['samples']==oracle and not r['mismatches']
            assert r['stats']==expected, (tag,r['stats'],expected)
            values[mode] = r['stats']['cycles']
            output.append(dict(launches_per_job=n,mode=mode,run=i,predicted=pred,
                               rtl=expected['cycles'],error=values[mode]-pred,
                               mhz=r['frequency_mhz'],**r['stats']))
        print(tag, 'predicted',pred,'measured',values[mode], '3 x 512 checked')
    gap=values['overlap']-values['uma']
    print('Gap',gap)
    assert gap == 1739-68*(n-1)
assert all(x['error']==0 for x in output)
with (folder/'crossover_results.csv').open('w',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=output[0].keys())
    writer.writeheader()
    writer.writerows(output)
nb = json.loads((folder/'FIR_Comparison.ipynb').read_text())
code = []
for i,c in enumerate(nb['cells']):
    if c['cell_type']=='code':
        assert nb['cells'][i+1]['cell_type']=='markdown'
        assert c['execution_count'] and not any(o['output_type']=='error' for o in c['outputs'])
        code.append(c)
assert len(code)==7
assert 'Crossover verified' in str(code[5]['outputs'])
assert str(report['pid']) in str(code[0]['outputs'])
img=next(o['data']['image/png'] for o in code[5]['outputs'] if 'image/png' in o.get('data',{}))
(folder/'crossover.png').write_bytes(base64.b64decode(''.join(img)))
print('All checks passed, kernel PID',report['pid'])
