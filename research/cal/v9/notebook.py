"""Build one executable KD240 notebook from the validated kit."""
import json,textwrap,csv
from pathlib import Path
kit=Path('build/v9/kit')
cells=[]
def cell(source,kind='code'):
    extra=dict(execution_count=None,outputs=[]) if kind=='code' else {}
    cells.append(dict(cell_type=kind,metadata={},source=source.strip().splitlines(True),**extra))
def md(t):cell(t,'markdown')
md("""# CAL v9 · KD240 measurements
**10 overlays · 52 settings · 30 shuffled rounds · 1,560 batches**

Read the saved outputs below or use **Restart & Run All** on an idle KD240 with the extracted kit. Running this notebook reprograms the FPGA. Each run writes a new directory of raw captures. Batch cycles exclude Python and host transfers. Positive gaps favor shared SRAM.

| Experiment | What to look for |
|---|---|
| FIR | A short sample misses the long CPU phase |
| Matrix and Sharpen | Switching priority reverses the winner |
| Centered difference | Equalizing address setup corrects the adjacent estimate at 68 launches |

The periodic RTL baseline at the end comes from host simulation. It is separate from the board measurements.""")
cell("""DATA_DIR = ''  # Leave blank when the notebook is beside v5, v6 and v8.""")
md('## 1 · Validate files and configure the measurement driver')
source=Path('research/cal/v5/board.py').read_text()
trial=Path('research/cal/kd240/verify.py').read_text().split('def main():')[0].replace('range(512)',"range(len(rec['expected']))")
man={v:json.loads((kit/v/'manifest.json').read_text()) for v in ('v5','v6','v8')}
cell(source[:source.index('root=')]+trial+source[source.index('def require'):source.index('for name,files')]+'''
base=Path(DATA_DIR or '.').resolve()
manifests='''+repr(man)+'''
for version,images in manifests.items():
    root=base/version
    for files in images.values():
        for file,h in files.items():
            require(digest(root/file)==h,'Invalid '+file)
print(model, 'PYNQ',pynq.__version__,'· all overlay files verified')
'''+source[source.index('def run_image'):].replace('512*len(data)',"len(next(iter(d['records'].values()))['expected'])*len(data)"))
md('## 2 · Run the board and check every output word and counter')
cell('''capture=base/('run_'+str(time.time_ns()))
capture.mkdir()
rows=[]
for version,images in manifests.items():
    root=base/version
    results=capture/version
    results.mkdir()
    for name in images:
        run_image(name)
        records=[json.loads(x) for x in (results/(name+'.jsonl')).read_text().splitlines()[1:]]
        for split,cmd in sorted(set((r['split'],r['command']) for r in records)):
            group=[r for r in records if (r['split'],r['command'])==(split,cmd)]
            require(sorted(r['round'] for r in group)==list(range(1,31)),'missing round')
            require(len(set(tuple(r['stats']) for r in group))==1,'counter variation')
            r=group[0]
            arch='D' if split else ('G' if cmd&128 else 'P')
            policy='split' if split else ('CPU' if cmd&64 else 'alternating')
            rows.append([version,name,arch,policy,r['reuse'],r['stats'][0],r['stats'][7],len(group)])
require(len(rows)==52,'condition count')
print('PASS · 1,560 batches · 660,480 words ·',capture.name)''')
md('## 3 · FIR phase coverage and arbitration\nG grants one request at a time. P allows disjoint bank accesses. D uses private memories and DMA.')
cell('''def table(headers,data):
    display(HTML('<table><thead><tr>'+''.join('<th>'+str(k)+'</th>' for k in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+str(x)+'</td>' for x in row)+'</tr>' for row in data)+'</tbody></table>'))
def get(v,n,a,r,p='alternating',column=5):
    found=[x[column] for x in rows if x[0]==v and x[1].startswith(n) and x[2]==a and x[4]==r and (a=='D' or x[3]==p)]
    require(len(found)==1,'ambiguous measurement')
    return found[0]
def fir(r,col=5):
    return get('v5','fir','D',r,column=col)-get('v5','fir','P',r,column=col)
f=[fir(3)+10*fir(3,6),fir(3)+5*fir(4,6),fir(13)]
require(f==[-1975,625,625],'FIR mismatch')
table(['FIR at 13','One step','Two phases','Measured'],[['Gap (cycles)']+f])
data=[]
for n,r in [('matrix',13),('matrix',22),('image',13),('image',23)]:
    d=get('v5',n,'D',r)
    data.append(['Sharpen' if n=='image' else 'Matrix',r]+[d-min(get('v5',n,a,r,p) for a in 'GP') for p in ['alternating','CPU']])
table(['Kernel','Launches','Alternating gap','CPU-first gap'],data)''')
md('## 4 · Centered difference near the crossover\nThe adjacent line uses counts 2 and 3. The odd pair uses 1 and 3. Error is prediction minus measured gap in cycles.')
cell('''comparison=[]
for v,label in [('v6','Original'),('v8','Padded')]:
    def gap(r):return get(v,'','D',r)-get(v,'','P',r)
    for r in [67,68,69]:
        adj=gap(3)+(r-3)*(gap(3)-gap(2))
        odd=gap(3)+(r-3)*(gap(3)-gap(1))/2
        comparison.append([label,r,get(v,'','P',r),get(v,'','D',r),gap(r),adj,odd,adj-gap(r)])
require([x[-1] for x in comparison]==[64,66,66,0,0,0],'gap mismatch')
table(['Firmware','R','P','D','Measured','Adjacent','Odd','Adj. error'],comparison)''')
md('## 5 · All 52 measured settings\nThe interval counter sums launch intervals within each job after the first launch interval. Raw files also contain host time, checksums and wait counts.')
cell("""headers=['Series','Image','Design','Policy','R','Cycles','Interval','Rounds']
with (capture/'summary.csv').open('w',newline='') as out:
    writer=csv.writer(out)
    writer.writerow(headers)
    writer.writerows(sorted(rows))
table(headers,sorted(rows))""")
md('## 6 · Separate host RTL study\nThese are saved Verilator results from 5,376 runs. The board experiments above cover selected settings only. [Reproduction scripts](https://github.com/dragonlord1129/Unified-memory-architecture/tree/uma-cal-v9/research/cal/v9)')
records=list(csv.DictReader(open('results/cal/v9/adjacent.csv')))
summary=[]
for pattern in ['alternate','triple']:
    for policy in 'AC':
        s=[float(x['loss_pct']) for x in records if x['policy']==policy and x['pattern']==pattern]
        summary.append([pattern,policy,len(s),sum(y>0 for y in s),sum(y>5 for y in s),round(max(s),2),0])
cell("table(['Schedule','Priority','Cases','Adjacent misses','Loss >5%','Worst %','Matched misses'],"+repr(summary)+")")
(kit/'CAL_v9.ipynb').write_text(json.dumps(dict(cells=cells,metadata={'kernelspec':dict(name='python3',display_name='Python 3',language='python')},nbformat=4,nbformat_minor=4),indent=1))
