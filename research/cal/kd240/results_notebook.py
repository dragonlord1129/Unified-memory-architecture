"""Extend the board package with the counter control and plots for a fresh PYNQ run."""
import json
import shutil
import sys
from pathlib import Path
from textwrap import dedent

from revalidate import OUT, audit, digest, require


def generate(bundle, dest):
    audit()
    dest.mkdir(parents=True, exist_ok=True)
    nb = json.loads((bundle/'KD240_CAL.ipynb').read_text())
    cells = nb['cells']

    def source(i):
        return ''.join(cells[i]['source'])

    def replace(i, text):
        cells[i]['source'] = dedent(text).strip().splitlines(True)

    def extra(kind, name, text):
        c = dict(cell_type=kind, id=name, metadata={}, source=dedent(text).strip().splitlines(True))
        if kind=='code':
            c.update(execution_count=None, outputs=[])
        return c

    files = json.loads((bundle/'manifest.json').read_text())
    ctl = 'mix_switch_off'
    files[ctl] = dict(id=files['mix_switch']['id'],sha256={})
    (dest/'overlays').mkdir(exist_ok=True)
    for tag,entry in files.items():
        meta = json.loads((OUT/'reports'/tag/'build.json').read_text())['meta']
        for suffix,field,control_file in [('bit','bit','uma.bit'),('hwh','hwh','uma.hwh'),('json','expected','expected.json')]:
            rel = f'overlays/{tag}.{suffix}'
            origin = bundle/'counter_off'/control_file if tag==ctl else bundle/rel
            checksum = digest(origin)
            require(checksum==meta[field+'_sha256'],rel)
            shutil.copyfile(origin,dest/rel)
            entry['sha256'][rel] = checksum
    replace(0, '''
    # KD240 · PYNQ hardware results
    **Shared SRAM and overlapping DMA | 11 standard images and 1 counter-disabled control**

    This notebook contains physical measurements. Scroll to **section 4** for the crossover plot, **section 5** for prediction checks and **section 6** for the counter comparison and routed timing. The saved outputs can be read offline.

    **Running all cells reprograms the FPGA 12 times.** Use the KD240 PYNQ kernel with the supplied overlays folder beside this notebook. Stop other FPGA clients first. Each run saves a new capture and leaves the final control image loaded.

    ## 1 · Identify the board and verify the files
    The firmware uses command 26 or 27 to select a bank. The number of launches per job varies by image and bank.
    ''')
    replace(2, 'FILES = '+repr(files)+'\nORDER = list(FILES)')
    replace(3,source(3).replace("cfg['name']==name", "cfg['name']==(name[:-4] if name.endswith('_off') else name) and (cfg.get('interval') is False)==name.endswith('_off')").replace("==11,", "==12,").replace('33 files','36 files'))
    replace(6, source(6).replace('all 11', 'all 12'))
    s = source(7).replace('/11]', '/12]')
    s = s[:s.index('    if abs(float(Clocks')] + """    ol = Overlay(str(bit(name)), download=False)
    check_map(ol)
    ol.clock_dict[0].update(enable=1, divisor0=15, divisor1=1)
    ol.download()
    require(ol.is_loaded(), 'Board did not load '+name)
""" + s[s.index('    mhz = float'):]
    replace(7,s.replace('pynq=pynq.__version__,started_ns',"""hwh_sha256=sha(bit(name).with_suffix('.hwh')), expected_sha256=sha(bit(name).with_suffix('.json')),
                pynq=pynq.__version__,started_ns"""))
    replace(9,source(9).replace('1320','1440').replace('len(D)==44','len(D)==48').replace('table(gaps)',"""print(f'PASS   {len(ORDER)} images   |   {len(records):,} batches   |   {512*len(records):,} verified words   |   0 mismatches')
print('Measured PL clock (MHz)', sorted(set(row['clock_mhz'] for row in records)))"""))
    replace(10,source(10).replace('predict held-out batch times','check ten timing predictions')+'\n\nThese are repeat measurements at previously selected targets. The separate blind workload study was performed in RTL simulation.')
    replace(12,source(12).replace('## 6','## 7'))
    replace(13,source(13).replace('11 images','12 images').replace('1,320','1,440').replace('675,840','737,280'))
    plot = extra('code','crossovers','''
    import io
    from IPython.display import Image
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    def show_plot(fig):
        buf = io.BytesIO()
        FigureCanvasAgg(fig).print_figure(buf,format='png',dpi=130,bbox_inches='tight')
        display(Image(data=buf.getvalue()))
    cases = {'mix_switch':'Mixed', 'mat_switch':'Matrix', 'mat_slow':'Paced matrix'}
    selected = [row for row in gaps if row['image'] in cases]
    fig = Figure(figsize=(9,3.8))
    ax = fig.subplots()
    for i,row in enumerate(selected):
        d = row['delta']
        color = '#067a67' if d>0 else '#405ac4'
        ax.barh(i,d,height=.57,color=color)
        ax.text(d+(10 if d>0 else -10),i,f'{d:+d}',va='center',ha='left' if d>0 else 'right',color=color,weight='bold')
    ax.set_yticks(range(len(selected)))
    ax.set_yticklabels([f"{cases[v['image']]}   ·   R = {v['R']}" for v in selected])
    ax.set_xlim(-530,530)
    ax.invert_yaxis()
    ax.axvline(0,color='#53637b',lw=1)
    ax.set_xlabel('DMA cycles minus shared cycles     |     Left favors DMA, right favors sharing')
    ax.set_title('One additional launch changes the faster memory organization',loc='left',pad=14,weight='bold')
    ax.set_axisbelow(True)
    ax.grid(axis='x',alpha=.19)
    for spine in ax.spines.values(): spine.set_visible(False)
    show_plot(fig)
    table(selected)
    ''')
    import csv
    with (OUT/'implementation.csv').open() as f:
        area = [{k:v[k] for k in ('image','WNS_ns','WHS_ns','LUT','FF','BRAM','DSP','DRC_warnings')} for v in csv.DictReader(f)]
    extras = [
        extra('markdown','all-timings','''### All 24 measured pairs

Each row compares the same launch count R on both systems. Each number was checked across 30 repetitions per system. The last two rows disable the interval counters.'''),
        extra('code','all-pairs','table(gaps)')]
    extra6 = [
        extra('markdown','measurement-cost','''## 6 · Interval counter cost and routed timing

The execution check uses this PYNQ run. Resource counts and slack are from the matching Vivado 2025.2 routed reports. Positive slack meets the 100 MHz target. The minimum hold margin is small. The 129 warnings per image comprise 128 DSP pipeline advisories and one unloaded-net warning.'''),
        extra('code','counter-check',"""for split in (0,1):
    for r in (11,12):
        on,off = [D[name,split,r] for name in ('mix_switch','mix_switch_off')]
        require(on[:7]+on[8:]==off[:7]+off[8:] and on[7]>0 and off[7]==0,'Counter effect')
print('PASS   Identical execution cycles with interval counters enabled and disabled')
area = """+repr(area)+"""
resources = {v['image']:v for v in area}
for k in ('LUT','FF','BRAM','DSP'):
    change = int(resources['mix_switch'][k])-int(resources['mix_switch_off'][k])
    print(f'{k:5s}  {change:+d}')
table(area)""")]
    nb['cells']=cells[:10]+[plot]+extras+cells[10:12]+extra6+cells[12:]
    for cell in nb['cells']:
        if cell['cell_type']=='code':
            compile(''.join(cell['source']),'KD240_Results.ipynb','exec')
            cell['metadata']={'jupyter':{'source_hidden':True},'collapsed':False}
    (dest/'KD240_Results.ipynb').write_text(json.dumps(nb,indent=1,ensure_ascii=False)+'\n')


if __name__=='__main__':
    generate(Path(sys.argv[1]),Path(sys.argv[2]))
