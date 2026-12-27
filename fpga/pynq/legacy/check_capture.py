"""Independently check the copied notebook capture and generate a timing figure."""
import hashlib
import json
from pathlib import Path
import sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

capture = Path(sys.argv[1])
root = capture.parent
data = json.loads(capture.read_text())
manifest = json.loads((root/'manifest.json').read_text())
sha = lambda name: hashlib.sha256((root/name).read_bytes()).hexdigest()
assert sha('manifest.json') == data['manifest_sha256']
gold = [int(x,16) for x in (root/'gold.hex').read_text().split()]
assert len(gold) == 512
assert gold == [sum((i+1+17*j+t)*(j+2+t) for t in range(4)) for j in range(4) for i in range(128)]
stats = []
for mode in ['serial','overlap','uma']:
    item = data['designs'][mode]
    assert item['pid'] == data['pid']
    assert item['bit_sha256'] == sha(mode+'.bit') == manifest['files'][mode+'.bit']
    assert item['split'] == int(mode != 'uma') and item['peripheral_id'] == '0x554d4101'
    assert len(item['runs']) == 3
    for run in item['runs']:
        assert run['samples'] == gold and run['status']==2 and not run['mismatches']
        assert run['stats'] == manifest['expected'][mode]
        assert run['frequency_mhz'] == item['frequency_mhz'] and abs(run['frequency_mhz']-100)<0.01
    stats.append(run['stats'])
    print(mode, item['frequency_mhz'], run['stats'])
cycles = [s['cycles'] for s in stats]
freq = data['designs']['uma']['frequency_mhz']
assert all(x['frequency_mhz']==freq for x in data['designs'].values())
fig = plt.figure(figsize=(10,4.6), facecolor='#f7f9fc')
ink='#152e47'
fig.text(.05,.88,'FIR-128 on the KD240',fontsize=21,weight='bold',color=ink)
fig.text(.05,.79,f'Four independent jobs   /   One launch per job   /   {freq:.3f} MHz   /   Three runs per design',fontsize=11,color=ink)
ax=fig.add_axes([.255,.26,.68,.45])
ax.set_facecolor('#f7f9fc')
ax.barh(range(3),cycles,color=['#71849c','#3165cb','#008477'],height=.57)
for i,n in enumerate(cycles):
    ax.text(-100,i,['Serial DMA','Overlapping DMA','Global UMA'][i],va='center',ha='right',color=ink,fontsize=12)
    ax.text(n+100,i,f'{n:,} cycles   ·   {n/freq:.2f} µs',va='center',color=ink,fontsize=11,weight='bold')
ax.set(xlim=(0,7900),ylim=(2.53,-.53))
ax.axis('off')
fig.text(.05,.135,'All 4,608 output comparisons passed.',fontsize=12,weight='bold',color='#007565')
fig.text(.05,.06,'Hardware counters exclude input setup, result readback, overlay loading and Python execution.',fontsize=10,color=ink)
fig.savefig(root/'comparison.png',dpi=150)
