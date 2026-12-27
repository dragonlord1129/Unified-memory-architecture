"""Resident KD240 UMA and overlapping-DMA benchmark. No downloads on a launch change."""
import asyncio
import hashlib
import html
import json
import os
from pathlib import Path
from time import monotonic, perf_counter_ns, time_ns

import ipywidgets as w
from IPython.display import display
from crossover import require, sha
from live_fir import fir_chart, prediction, meter, panel, TEAL, BLUE, INK, MUTED, LINE

ROOT = Path(__file__).resolve().parent
MODES = ('uma','overlap')
LABELS = ('Global UMA','Overlapping DMA')
FIELDS = 'cycles gpu_cycles dma_cycles overlap_cycles dma_words count total'.split()


class Resident:
    def __init__(self):
        from pynq import Clocks, MMIO, Overlay
        require('KD240' in Path('/proc/device-tree/model').read_text(), 'Expected KD240')
        self.spec = json.loads((ROOT/'cross_manifest.json').read_text())
        for name,digest in json.loads((ROOT/'dual_hashes.json').read_text()).items():
            require(sha(name)==digest, 'Wrong file: '+name)
        self.gold = [int(v,16) for v in (ROOT/'gold.hex').read_text().split()]
        oracle = [sum((1+17*j+i+t)*(2+j+t) for t in range(4)) for j in range(4) for i in range(128)]
        require(self.gold==oracle,'FIR reference is inconsistent')
        self.ol = ol = Overlay(str(ROOT/'dual.bit'),download=False)
        blocks = [ol.ip_dict[k] for k in ('uma_0','dma_0')]
        for i,ip in enumerate(blocks):
            require((ip['phys_addr'],ip['addr_range'])==(0xa0000000+i*4096,4096),'Wrong AXI map')
        ol.clock_dict[0].update(enable=1,divisor0=15,divisor1=1)
        ol.download()
        self.mhz = Clocks.fclk0_mhz
        require(ol.is_loaded() and abs(self.mhz-100)<0.01,'Check PL0 frequency')
        self.ports = [MMIO(ip['phys_addr'],4096) for ip in blocks]
        self.bit_hash = sha('dual.bit')
        self.validate()

    def validate(self):
        from pynq import Clocks
        require(self.ol.is_loaded(),'Overlay changed. Run the dashboard cell again.')
        require(Clocks.fclk0_mhz==self.mhz,'PL0 frequency changed')
        for i,mm in enumerate(self.ports):
            require(mm.read(0x24)==0x554d4102 and mm.read(0x28)==i,'Wrong core ID')
            require(not mm.read(4)&1,'Another batch is running')

    def measure(self,n):
        require(n in (26,27),'Choose 26 or 27')
        t0 = perf_counter_ns()
        self.validate()
        pair = dict(launches=n,designs={},mhz=self.mhz,bit_sha256=self.bit_hash,
                    timestamp=self.ol.timestamp, pid=os.getpid())
        # Keep the original isolated execution protocol. The other SoC stays reset.
        for mode,mm in zip(MODES,self.ports):
            before = mm.read(0x30)
            mm.write(0,n)
            deadline = monotonic()+1
            while True:
                status = mm.read(4)
                if status & 6: break
                if monotonic() > deadline:
                    mm.write(0,2)
                    raise TimeoutError(mode+' timed out')
            require(status==2 and mm.read(0x2c)==n,mode+' launch failed')
            batch = mm.read(0x30)
            require(batch==(before+1)&0xffffffff,mode+' stale data')
            stats = {k:mm.read(8+i*4) for i,k in enumerate(FIELDS)}
            # Use device MMIO reads only within the aligned result aperture.
            samples = mm.array[512:1024].tolist()
            require(stats['count']==512 and samples==self.gold,mode+' output mismatch')
            require(0 < stats['cycles'] and stats['gpu_cycles']<=stats['cycles'] and
                    stats['overlap_cycles']<=min(stats['dma_cycles'],stats['gpu_cycles']),
                    mode+' inconsistent activity counters')
            pair['designs'][mode] = dict(stats=stats,samples=samples,batch=batch,
                prediction=prediction(self.spec['calibration'],mode,n))
        pair['gap'] = pair['designs']['overlap']['stats']['cycles']-pair['designs']['uma']['stats']['cycles']
        pair['readback_ms'] = (perf_counter_ns()-t0)/1e6
        return pair


def score(history,n):
    pair = history[n]
    gap = pair['gap']
    winner = LABELS[gap<0] if gap else 'Tie'
    lead = f'{winner} wins by {abs(gap)} cycles' if gap else 'Tie'
    color = TEAL if gap>0 else BLUE if gap<0 else INK
    caption = (f"{n} launches per job &nbsp;·&nbsp; {n*4} GPU launches &nbsp;·&nbsp; "
               f"{abs(gap)/pair['mhz']:.3f} µs apart")
    rows=[]
    scale=max(45,max(abs(p['gap']) for p in history.values()))
    for r in (26,27):
        item=history.get(r)
        val=item['gap'] if item else 0
        length=abs(val)*46/scale
        x=50-length if val<0 else 50
        c=BLUE if val<0 else TEAL
        text=('UMA' if val>0 else 'DMA')+f' +{abs(val)}' if val else ('Tie' if item else 'Pending')
        rows.append(f'''<div style="display:grid;grid-template-columns:37px 1fr 82px;align-items:center;gap:6px;
        font-weight:{700 if r==n else 400};background:{'#eef3f8' if r==n else '#fff'};padding:5px 7px;border-radius:5px">
        <span>{'▸ ' if r==n else ''}{r}</span><div style="background:#e2e9ef;height:13px;position:relative;border-radius:3px">
        <div style="position:absolute;left:{x}%;width:{length}%;height:100%;background:{c};border-radius:3px"></div>
        <div style="position:absolute;left:50%;height:100%;border-left:1px solid {INK}"></div></div>
        <span style="text-align:right;color:{c}">{text}</span></div>''')
    cards=[]
    for mode,label,c in zip(MODES,LABELS,(TEAL,BLUE)):
        rec=pair['designs'][mode]
        s=rec['stats']
        count=s['cycles']
        gpu=100*s['gpu_cycles']/count
        dma=s['dma_cycles']
        shared=s['overlap_cycles']
        fraction=100*shared/dma if dma else 0
        detail=f'{shared:,} of {dma:,} DMA cycles · {s["dma_words"]:,} words' if dma else 'Shared SRAM · no transfers'
        selected=(mode=='uma' and gap>0) or (mode=='overlap' and gap<0)
        cards.append(f'''<div style="flex:1;min-width:205px;border-top:3px solid {c};padding:9px 2px 0">
        <b style="color:{c}">{label}</b> {'&nbsp; ✓ Faster' if selected else ''}
        <div><strong style="font-size:22px">{count:,}</strong> cycles · {count/pair['mhz']:.3f} µs</div>
        <div style="color:{MUTED};font-size:12px;margin:1px 0 11px">Predicted {rec['prediction']:,} · Error {count-rec['prediction']:,} cycles</div>
        GPU busy <b>{gpu:.2f}%</b> · {s['gpu_cycles']:,} cycles{meter(gpu,c)}
        DMA overlap <b>{f'{fraction:.2f}%' if dma else 'N/A'}</b>{meter(fraction,c)}
        <span style="font-size:12px;color:{MUTED}">{detail}</span></div>''')
    return panel(f'''<div style="font-size:23px;font-weight:700;color:{color}">{lead}</div>
    <div style="color:{MUTED}">{caption}</div>
    <div style="display:flex;justify-content:space-between;margin:12px 88px 2px 49px;font-size:12px">
    <b style="color:{BLUE}">← DMA faster</b><span>Lead in cycles</span><b style="color:{TEAL}">UMA faster →</b></div>
    {''.join(rows)}<div style="display:flex;flex-wrap:wrap;gap:16px;margin-top:12px">{''.join(cards)}</div>''')


class Dashboard:
    def __init__(self):
        self.history={}
        self.seq=0
        self.task=None
        self.closed=False
        self.choice=w.ToggleButtons(options=[('26 launches',26),('27 launches',27)],
                                    button_style='primary',layout=w.Layout(width='auto'))
        self.choice.style.button_width='115px'
        self.play=w.ToggleButton(description='Auto play',icon='play',layout=w.Layout(width='110px'))
        self.rerun=w.Button(description='Run again',icon='refresh',layout=w.Layout(width='112px'))
        self.jobs=w.Dropdown(options=[('All FIR jobs',-1)]+[(f'Job {j+1}',j) for j in range(4)],
                             layout=w.Layout(width='134px'))
        self.status=w.HTML()
        self.metrics=w.HTML()
        self.chart=w.HTML()
        controls=w.HBox([self.choice,self.play,self.rerun,self.jobs],layout=w.Layout(flex_flow='row wrap'))
        self.widget=w.VBox([controls,self.status,self.metrics,self.chart],layout=w.Layout(width='100%',max_width='940px'))
        self.choice.observe(lambda change:self.update(change['new']),names='value')
        self.play.observe(self.animate,names='value')
        self.rerun.on_click(lambda button:self.update(self.choice.value))
        self.jobs.observe(lambda change:self.plot(),names='value')

    def message(self,text,color=MUTED):
        self.status.value=f'<div style="padding:6px 2px;color:{color};font:13px sans-serif">{html.escape(text)}</div>'

    def plot(self):
        pair=self.history.get(self.choice.value)
        if not pair: return
        self.chart.value=panel(f'''<div style="display:flex;justify-content:space-between;flex-wrap:wrap">
        <b>FIR-128 · Output samples</b><b style="color:{TEAL}">✓ Both designs match all 512 values</b></div>
        <div style="font-size:12px;margin:5px 0"><b style="color:{TEAL}">━ UMA</b> &nbsp;
        <b style="color:{BLUE}">┄ DMA</b> &nbsp; ○ Reference · identical traces overlap</div>'''
        +fir_chart(pair,self.board.gold,self.jobs.value))

    def update(self,n):
        if self.closed: return
        try:
            pair=self.board.measure(n)
            self.seq+=1
            pair['sequence']=self.seq
            self.history[n]=pair
            self.metrics.value=score(self.history,n)
            self.plot()
            self.message(f"● Live KD240   ·   {pair['mhz']:.3f} MHz   ·   Run {self.seq}   ·   "
                         f"{pair['readback_ms']:.1f} ms for both runs and readback",TEAL)
            if not self.play.value:
                self.save(n)
        except Exception as exc:
            self.stop()
            self.metrics.value=self.chart.value=''
            self.message('Stopped. '+str(exc)+' Run the dashboard cell to reconnect.','#ad251d')

    def save(self,n):
        target=ROOT/f'dual-live-{n}.json'
        tmp=target.with_suffix(f'.{time_ns()}.tmp')
        tmp.write_text(json.dumps(self.history[n]))
        tmp.replace(target)

    async def loop(self):
        while self.play.value and not self.closed:
            await asyncio.sleep(2)
            if self.play.value and not self.closed:
                self.choice.value=53-self.choice.value

    def animate(self,change):
        on=change['new']
        self.play.description='Pause' if on else 'Auto play'
        self.play.icon='pause' if on else 'play'
        self.play.button_style='warning' if on else ''
        if on:
            self.task=asyncio.get_running_loop().create_task(self.loop())
        elif self.task:
            self.task.cancel()
            self.task=None
            for n in self.history:
                self.save(n)

    def stop(self):
        self.closed=True
        self.play.value=False
        self.choice.disabled=self.rerun.disabled=self.play.disabled=True


def launch():
    ui=Dashboard()
    display(ui.widget)
    ui.message('Loading both designs once…')
    ui.board=Resident()
    ui.update(27)
    ui.update(26)
    return ui
