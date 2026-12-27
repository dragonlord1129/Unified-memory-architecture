"""Live KD240 FIR dashboard. Every pair is measured sequentially on the same fabric."""
import base64
from contextlib import redirect_stdout
from datetime import datetime, timezone
import html
import io
import json
from time import monotonic, time_ns

import ipywidgets as w
from IPython.display import display
from benchmark import run_fir
from crossover import ROOT, load_design, prepare, require, sha

TEAL, BLUE, INK = '#00786d', '#3059bf', '#152e44'
MUTED, LINE = '#496379', '#d8e3ed'
MODES = ('uma', 'overlap')
NAMES = ('Global UMA', 'Overlapping DMA')


def prediction(cal, mode, n):
    step = cal[f'{mode}_1_2'] - cal[f'{mode}_1_1']
    later = cal[f'{mode}_1_3'] - cal[f'{mode}_1_2']
    return cal[f'{mode}_4_1'] + 4*(step+(n-2)*later)


def image_svg(content, width, height, alt):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
           f'font-family="DejaVu Sans,sans-serif" font-size="12" fill="{INK}">{content}</svg>')
    encoded = base64.b64encode(svg.encode()).decode()
    return f'<img style="display:block;width:100%;max-height:260px" alt="{html.escape(alt)}" src="data:image/svg+xml;base64,{encoded}">'


def fir_chart(pair, gold, job):
    a, b = [pair['designs'][m]['samples'] for m in MODES]
    jobs = range(4) if job == -1 else [job]
    width = 728 / len(jobs)
    parts = []
    for val in (0, 1200, 2400, 3600, 4800):
        y = 184 - val*145/4800
        parts.append(f'<path d="M48 {y}H782" stroke="{LINE}"/><text x="40" y="{y+4}" text-anchor="end">{val:,}</text>')
    for k,j in enumerate(jobs):
        left = 52 + k*width
        def point(i, vector):
            return left + (width-16)*i/127, 184-vector[128*j+i]*145/4800
        parts.append(f'<text x="{left+width/2-8}" y="18" font-weight="bold" text-anchor="middle">Job {j+1}</text>')
        for v,col,dashes,stroke in ((a,TEAL,'',4),(b,BLUE,'6 5',2)):
            pts = ' '.join('%.2f,%.2f'%point(i,v) for i in range(128))
            parts.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="{stroke}" stroke-dasharray="{dashes or "none"}"/>')
        for i in list(range(0,128,16))+[127]:
            x,y = point(i,gold)
            parts.append(f'<circle cx="{x}" cy="{y}" r="3.3" fill="white" stroke="{INK}" stroke-width="1.5"/>')
        for i in (0,127):
            x,_ = point(i,gold)
            parts.append(f'<text x="{x}" y="202" text-anchor="middle">{128*j+i}</text>')
    parts.append('<text x="413" y="224" text-anchor="middle">Output index</text>')
    return image_svg(''.join(parts),800,230,'FIR outputs from both designs and the software reference')


def panel(body):
    return f'<div style="background:white;color:{INK};border:1px solid {LINE};border-radius:12px;padding:14px 16px;margin:5px 0;font:14px/1.45 sans-serif;font-variant-numeric:tabular-nums">{body}</div>'


def meter(value, color):
    return (f'<div style="height:7px;border-radius:5px;background:#e6edf3;margin:6px 0 10px">'
            f'<div style="background:{color};height:100%;border-radius:5px;width:{value:.4f}%"></div></div>')


def render(history, n, gold, job):
    pair = history[n]
    gap = pair['gap']
    color = TEAL if gap>0 else BLUE if gap<0 else INK
    winner = 'Global UMA' if gap>0 else 'Overlapping DMA'
    headline = f'{winner} leads by {abs(gap)} cycles' if gap else 'Both designs tied'
    top = (f'<div style="font-size:22px;font-weight:700;color:{color}">{headline}</div>'
           f'{n} launches per job · {4*n} launches · {pair["mhz"]:.3f} MHz · '
           f'{abs(gap)/pair["mhz"]:.3f} µs difference')
    bars = []
    for r in (26,27):
        item = history.get(r)
        val = item['gap'] if item else 0
        left = 50 if val>=0 else 50-abs(val)*45/max(45,abs(val))
        length = abs(val)*45/max(45,abs(val))
        emphasis = 'bold' if n==r else 'normal'
        label = f'{val:+d}' if item else '—'
        bars.append(f'''<div style="display:grid;grid-template-columns:35px 1fr 54px;align-items:center;gap:8px;margin:6px 0;font-weight:{emphasis}">
        <span>{r}</span><div style="position:relative;height:14px;background:#eef3f7;border-radius:3px">
        <div style="position:absolute;left:{left}%;width:{length}%;height:100%;background:{TEAL if val>=0 else BLUE};border-radius:3px"></div>
        <div style="position:absolute;left:50%;height:100%;border-left:1px solid {INK}"></div></div>
        <span style="text-align:right">{label}</span></div>''')
    body = top + '<div style="margin-top:12px"><b>Measured gap</b> · DMA minus UMA, cycles</div>'+''.join(bars)
    body += f'<div style="display:flex;justify-content:space-between;font-size:12px"><b style="color:{BLUE}">← DMA faster</b><b style="color:{TEAL}">UMA faster →</b></div>'
    cards = []
    for mode,label,col in zip(MODES,NAMES,(TEAL,BLUE)):
        rec = pair['designs'][mode]
        s = rec['stats']
        c = s['cycles']
        gpu = 100*s['gpu_cycles']/c
        dma = s['dma_cycles']
        both = s['overlap_cycles']
        overlap = 100*both/dma if dma else 0
        detail = f'{both:,} / {dma:,} DMA cycles' if dma else 'No DMA transfers'
        cards.append(f'''<div style="min-width:190px;flex:1">
        <b style="color:{col}">{label}</b>
        <div><strong style="font-size:22px">{c:,}</strong> cycles · {c/pair['mhz']:.3f} µs</div>
        <div style="color:{MUTED};font-size:13px">Model {rec['prediction']:,} · Error {c-rec['prediction']:+d} cycles</div>
        <div style="margin-top:12px">GPU busy <b>{gpu:.2f}%</b> · {s['gpu_cycles']:,} cycles</div>{meter(gpu,col)}
        DMA overlap <b>{f'{overlap:.2f}%' if dma else 'N/A'}</b>{meter(overlap,col)}
        <div style="color:{MUTED};font-size:13px">{detail} · {s['dma_words']:,} words copied</div></div>''')
    body += '<div style="border-top:1px solid #d8e3ed;padding-top:12px;margin-top:12px;display:flex;flex-wrap:wrap;gap:20px">'+''.join(cards)+'</div>'
    chart = (f'<div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px"><b>FIR-128 output</b>'
             f'<b style="color:{TEAL}">512/512 correct on each design · max error 0</b></div>'
             f'<div style="font-size:12px;margin:6px 0"><b style="color:{TEAL}">━ UMA</b> &nbsp; '
             f'<b style="color:{BLUE}">┄ DMA</b> &nbsp; ○ Reference · matching traces coincide</div>'
             +fir_chart(pair,gold,job))
    return panel(body), panel(chart)


class LiveFIR:
    def __init__(self):
        with redirect_stdout(io.StringIO()):
            self.info = prepare()
        self.spec = json.loads((ROOT/'cross_manifest.json').read_text())
        self.gold = [int(x,16) for x in (ROOT/'gold.hex').read_text().split()]
        self.history = {}
        self.busy = False
        self.seq = 0
        self.choice = w.ToggleButtons(options=[('26 launches',26),('27 launches',27)],value=26,
                                      layout=w.Layout(width='auto'))
        self.refresh = w.Button(description='Run again',icon='refresh',button_style='primary',layout=w.Layout(width='125px'))
        self.jobs = w.Dropdown(options=[('All four jobs',-1)]+[(f'Job {i+1}',i) for i in range(4)],
                               layout=w.Layout(width='150px'))
        self.status = w.HTML()
        self.metrics = w.HTML()
        self.plot = w.HTML()
        self.buttons = w.HBox([self.choice,self.refresh,self.jobs],layout=w.Layout(flex_flow='row wrap',align_items='center'))
        self.widget = w.VBox([self.buttons,self.status,self.metrics,self.plot],layout=w.Layout(width='100%',max_width='940px'))
        self.choice.observe(self.changed,names='value')
        self.jobs.observe(self.redraw,names='value')
        self.refresh.on_click(self.repeat)

    def changed(self, change):
        self.measure(change['new'])

    def repeat(self, _):
        self.measure(self.choice.value)

    def redraw(self, *_):
        n = self.choice.value
        if n in self.history and not self.busy:
            self.metrics.value, self.plot.value = render(self.history,n,self.gold,self.jobs.value)

    def message(self, text, color=MUTED):
        self.status.value = f'<div style="color:{color};font:13px sans-serif;padding:6px 2px">{html.escape(text)}</div>'

    def measure(self, n):
        if self.busy:
            return
        self.busy = True
        self.choice.disabled = self.refresh.disabled = self.jobs.disabled = True
        self.metrics.value = self.plot.value = ''
        self.history.pop(n,None)
        start = monotonic()
        try:
            from pynq import Clocks
            pair = dict(launches=n, designs={}, pid=self.info['pid'])
            for k,(mode,label) in enumerate(zip(MODES,NAMES)):
                tag = f'{mode}_{n}'
                self.message(f'{k+1}/2  ·  Loading {label} and measuring {n} launches per job…')
                require(sha(tag+'.bit')==self.spec['files'][tag+'.bit'] and
                        sha(tag+'.hwh')==self.spec['files'][tag+'.hwh'],'Overlay files changed')
                ol,mm = load_design(tag,mode=='overlap')
                stats,samples = run_fir(mm)
                mhz = Clocks.fclk0_mhz
                require(mm.read(4)==2 and samples==self.gold and len(samples)==512,'FIR verification failed')
                require(stats['cycles']>0 and stats['gpu_cycles']<=stats['cycles'] and
                        stats['overlap_cycles']<=min(stats['gpu_cycles'],stats['dma_cycles']),'Invalid counters')
                require(abs(mhz-100)<0.01 and mhz==pair.setdefault('mhz',mhz),'Clock mismatch')
                pair['designs'][mode]=dict(stats=stats,samples=samples,bit_sha256=sha(tag+'.bit'),
                    prediction=prediction(self.spec['calibration'],mode,n))
                del mm,ol
            a,b = [pair['designs'][m]['stats']['cycles'] for m in MODES]
            pair.update(gap=b-a,elapsed=monotonic()-start,utc=datetime.now(timezone.utc).isoformat())
            self.seq += 1
            pair['sequence']=self.seq
            self.history[n] = pair
            dest = ROOT/f'live-{n}.json'
            tmp = dest.with_suffix(f'.{time_ns()}.tmp')
            tmp.write_text(json.dumps(pair,indent=2))
            tmp.replace(dest)
            self.message(f"✓ KD240  ·  Measurement {self.seq}  ·  {pair['elapsed']:.1f} s including overlay changes  ·  Latest pair per setting",TEAL)
        except Exception as exc:
            self.history.pop(n,None)
            self.message(f'Measurement failed: {exc}. Check the board and retry.','#b3261e')
        finally:
            self.busy = False
            self.choice.disabled = self.refresh.disabled = self.jobs.disabled = False
        self.redraw()


def launch():
    dashboard = LiveFIR()
    display(dashboard.widget)
    dashboard.measure(27)
    if 27 in dashboard.history:
        dashboard.measure(26)
    return dashboard
