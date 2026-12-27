"""Create the board notebook. Only the generated ipynb and overlays are needed on PYNQ."""
from pathlib import Path
import json,sys,hashlib
from textwrap import dedent

def make(folder):
    cells=[]
    def cell(kind,s):
        c=dict(cell_type=kind,metadata={},id='cal-%02d'%len(cells),source=dedent(s).strip().splitlines(True))
        if kind=='code':c.update(execution_count=None,outputs=[])
        cells.append(c)
    def md(s):cell('markdown',s)
    def code(s):cell('code',s)
    manifest=json.loads((folder/'manifest.json').read_text())
    assert len(manifest)==11
    md("""
    # KD240 · Resident launch experiments
    **11 overlays · 2 memory organizations · 2 firmware banks · 30 trials each**

    Extract the entire board ZIP into a writable Jupyter directory on the Kria KD240. Keep this notebook and the overlays directory together. Select the PYNQ kernel and use **Restart Kernel and Run All**. Stop other FPGA clients first. Section 3 replaces the current programmable-logic configuration 11 times and leaves the last image loaded. The board must have its normal cooling.

    The notebook validates the entire package before the first download. Each completed run creates a fresh results directory and a ZIP for download. Any mismatch stops the run and leaves the completed trials and diagnostics on disk. For a second independent capture, cold-boot the board and run again.

    ## 1 · Verify board, files and address maps
    No overlay is programmed in this section. The image order places calibration before its associated tests. Commands 26 and 27 select firmware banks A and B. The actual launch counts differ by image.
    """)
    code(r'''
    import csv, hashlib, html, json, platform, shutil, struct, time, traceback
    from pathlib import Path
    from collections import Counter
    from statistics import median
    from IPython.display import display, HTML, FileLink
    import pynq
    from pynq import Overlay, MMIO, Clocks

    ROOT = Path.cwd()
    MODEL = Path('/proc/device-tree/model').read_bytes().rstrip(b'\x00').decode()
    def require(ok, message):
        if not ok:
            raise RuntimeError(message)
    def sha(file):
        return hashlib.sha256(file.read_bytes()).hexdigest()
    def table(rows):
        def esc(s): return html.escape(str(s))
        display(HTML('<table><thead><tr>' + ''.join('<th>'+esc(s)+'</th>' for s in rows[0]) +
                     '</tr></thead><tbody>' + ''.join('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in row.values())+
                     '</tr>' for row in rows) + '</tbody></table>'))
    def save_csv(name, rows):
        with (OUT/name).open('w', newline='') as f:
            w = csv.DictWriter(f, list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    require('KD240' in MODEL.upper(), 'This package targets the Kria KD240 only')
    print(MODEL, ' | PYNQ', pynq.__version__, ' | Python', platform.python_version())
    ''')
    code("FILES = "+repr(manifest)+"\nORDER = "+repr(list(manifest)))
    code('''
    def check_map(ol):
        for i, ip in enumerate(('uma_0', 'dma_0')):
            desc = ol.ip_dict[ip]
            require((desc['phys_addr'],desc['addr_range']) == (0xA0000000+4096*i,4096), 'Address map mismatch for '+ip)
    def bit(name): return ROOT/'overlays'/(name+'.bit')
    def checked_image(name):
        record = FILES[name]
        for relative, checksum in record['sha256'].items():
            path = ROOT/relative
            require(path.is_file() and sha(path)==checksum, 'Missing or mismatched file '+relative)
        cfg = json.loads(bit(name).with_suffix('.json').read_text())
        require(cfg['name']==name and cfg['id']==record['id'], 'Wrong build tag for '+name)
        require(set(cfg['records'])=={'0-26','0-27','1-26','1-27'}, 'Incomplete records')
        for x in cfg['records'].values():
            require(len(x['expected'])==512 and len(x['stats'])==13, 'Incomplete reference')
        return cfg
    def label(cfg,s):
        return 'Overlap DMA' if s else ('Precise' if cfg['shared_bank_mode']==2 else 'Global')
    plan = []
    require(len(ORDER)==len(set(ORDER))==11, 'Incomplete package')
    for name in ORDER:
        cfg = checked_image(name)
        check_map(Overlay(str(bit(name)), download=False))
        plan.append(dict(image=name,shared=label(cfg,0),A=cfg['records']['0-26']['reuse'],
                         B=cfg['records']['0-27']['reuse'],grant_cycles=2+cfg['gap'],DMA_cycles=2+cfg['pace']))
    table(plan)
    print('Preflight passed for all 33 files and both AXI windows on each overlay.')
    ''')
    md("""
    ## 2 · Acquisition and validation
    The marker interval covers the firmware's timed region. The total includes setup and collection through the final marker. Each resident interval starts with the second accepted launch of a job or later. Hardware counts are compared exactly with the RTL reference. Host timing includes Python, polling, readback and validation and has a different meaning.
    """)
    code('''
    FIELDS = 'cycles gpu_busy dma_busy simultaneous dma_words count total period cpu_wait gpu_wait joint launches image_id'.split()
    OFFSETS = list(range(8,36,4)) + list(range(52,76,4))
    def sample(port,s,cmd,cfg):
        rec = cfg['records'][f'{s}-{cmd}']
        rd = lambda a: int(port.read(a))
        require(rd(0x24)==0x43414c01 and rd(0x28)==s and rd(0x48)==cfg['id'], 'Wrong image or core')
        require(not rd(4)&1, 'Peripheral already busy')
        before = rd(0x30)
        t0 = time.perf_counter_ns()
        port.write(0,cmd)
        deadline = time.monotonic()+3
        while True:
            status = rd(4)
            if status & 4:
                raise RuntimeError(f'Hardware error {status:#x}, total={rd(32)}')
            if status == 2: break
            if time.monotonic() > deadline:
                port.write(0,2)
                raise TimeoutError(f'Batch timed out, last status {status:#x}. Reset command issued.')
        after = rd(0x30)
        require((after-before)%2**32==1 and rd(0x2c)==cmd,'Stale completion or wrong firmware bank')
        stats = [rd(a) for a in OFFSETS]
        wrong = {key:(got,want) for key,got,want in zip(FIELDS,stats,rec['stats']) if got!=want}
        require(not wrong,f'Hardware vs RTL counter mismatch (actual, expected) {wrong}')
        words = [rd(0x800+4*i) for i in range(512)]
        for i,(got,want) in enumerate(zip(words,rec['expected'])):
            if got!=want:
                raise RuntimeError(f'Output {i} = {got:#x}, expected {want:#x}')
        elapsed = (time.perf_counter_ns()-t0)/1e6
        return dict(split=s, command=cmd, reuse=rec['reuse'], before=before, after=after,
                    stats=stats, host_ms=elapsed, words_sha256=hashlib.sha256(struct.pack('<512I',*words)).hexdigest())
    ''')
    md("""
    ## 3 · Program and measure all 11 images
    This cell starts the hardware runs. It rotates both bank and core order, checks the completion sequence and verifies all 512 words for every batch. Each finished image writes one JSONL file with 120 records plus metadata. If a check fails, inspect failure.json before retrying.
    """)
    code(r'''
    OUT = ROOT/'results'/('kd240-'+str(time.time_ns()))
    OUT.mkdir(parents=True)
    (OUT/'plan.json').write_text(json.dumps(plan,indent=2))
    def acquire(name,number):
        cfg = checked_image(name)
        print(f'[{number:02d}/11] {name}   ',end='',flush=True)
        if abs(float(Clocks.fclk0_mhz)-100)>=0.1:
            Clocks.fclk0_mhz = 100.0
        require(abs(float(Clocks.fclk0_mhz)-100)<0.1, "Cannot set PL0 to 100 MHz")
        ol = Overlay(str(bit(name)))
        require(ol.is_loaded(), 'Board did not load '+name)
        check_map(ol)
        if abs(float(Clocks.fclk0_mhz)-100)>=0.1:
            Clocks.fclk0_mhz = 100.0
        mhz = float(Clocks.fclk0_mhz)
        require(abs(mhz-100)<0.1, f'Unexpected PL clock {mhz} MHz')
        ports = [MMIO(0xA0000000+i*4096,4096) for i in range(2)]
        meta = dict(name=name,clock_mhz=mhz,bit_sha256=sha(bit(name)),board=MODEL,
                    pynq=pynq.__version__,started_ns=time.time_ns())
        with (OUT/(name+'.jsonl')).open('x') as log:
            print(json.dumps(meta),file=log,flush=True)
            for rep in range(30):
                for c in range(2):
                    for z in range(2):
                        s = z ^ (rep%2)
                        cmd = 26+(c ^ (rep%2))
                        try:
                            trial = sample(ports[s],s,cmd,cfg)
                        except Exception as exc:
                            raise RuntimeError(f'{name}, round {rep+1}, core {s}, bank {cmd}: {exc}') from exc
                        print(json.dumps(dict(trial,round=rep+1)),file=log,flush=True)
        print(f'PASS   {mhz:.3f} MHz    120 batches    61,440 words',flush=True)
    print('Capture directory',OUT)
    for number,name in enumerate(ORDER,1):
        try:
            acquire(name,number)
        except BaseException:
            (OUT/'failure.json').write_text(json.dumps(dict(image=name,traceback=traceback.format_exc()),indent=2))
            raise
    ''')
    md("""
    ## 4 · Audit saved trials and summarize hardware timing
    An optimal design has the lower marker count. A positive DMA minus shared difference favors shared SRAM. The tables below use measured board counters recovered from the logs.
    """)
    code('''
    D, records, summary, gaps = {}, [], [], []
    for name in ORDER:
        cfg = checked_image(name)
        with (OUT/(name+'.jsonl')).open() as f:
            meta = json.loads(next(f))
            trials = [json.loads(line) for line in f]
        require(meta['name']==name and meta['bit_sha256']==sha(bit(name)), 'Wrong capture '+name)
        hist = Counter()
        prev = {}
        for v in trials:
            s,cmd,r = v['split'],v['command'],v['reuse']
            ref = cfg['records'][f'{s}-{cmd}']
            require(v['stats']==ref['stats'] and r==ref['reuse'], 'Counter audit failed')
            require(v['words_sha256']==hashlib.sha256(struct.pack('<512I',*ref['expected'])).hexdigest(),'Word audit failed')
            require((v['after']-v['before'])%2**32==1 and prev.get(s,v['before'])==v['before'],'Sequence gap')
            prev[s]=v['after']
            hist[s,cmd,v['round']]+=1
            D[name,s,r]=v['stats']
            records.append(dict(image=name,architecture=label(cfg,s),round=v['round'],bank=cmd,reuse=r,
                                clock_mhz=meta['clock_mhz'],host_ms=v['host_ms'],**dict(zip(FIELDS,v['stats']))))
        require(hist==Counter((s,c,r) for s in (0,1) for c in (26,27) for r in range(1,31)), 'Missing trial')
        for cmd in (26,27):
            r = cfg['records'][f'0-{cmd}']['reuse']
            u,d = D[name,0,r][0], D[name,1,r][0]
            gaps.append(dict(image=name,R=r,shared=label(cfg,0),shared_cycles=u,dma_cycles=d,
                             delta=d-u,winner=label(cfg,0) if u<d else 'DMA' if u>d else 'Tie'))
            for s in (0,1):
                stats=D[name,s,r]
                times=[x['host_ms'] for x in trials if x['command']==cmd and x['split']==s]
                summary.append(dict(image=name,architecture=label(cfg,s),bank=cmd,R=r,trials=len(times),
                                    marker_us=stats[0]/meta['clock_mhz'],host_ms_median=median(times),
                                    **dict(zip(FIELDS,stats))))
    require(len(records)==1320 and len(D)==44,'Incomplete acquisition')
    save_csv('trials.csv',records)
    save_csv('summary.csv',summary)
    save_csv('gaps.csv',gaps)
    table(gaps)
    ''')
    md("""
    ## 5 · Test crossovers and predict held-out batch times
    The calibration traces supply the measured terminal cost and resident interval sum. Mixed jobs use odd and even anchors, alternating FIR uses two phases, and the matrix schedule repeats after six launches. All predictions below use physical calibration counters.
    """)
    code('''
    def t(name,s,r): return D[name,s,r][0]
    predictions=[]
    def compare(target,s,r,base,anchor,period_image,length,period_r):
        require((r-anchor)%length==0,'Wrong phase anchor')
        predicted=t(base,s,anchor)+(r-anchor)//length*D[period_image,s,period_r][7]
        observed=t(target,s,r)
        predictions.append(dict(image=target,core='DMA' if s else 'Precise',R=r,predicted=predicted,
                                observed=observed,error=predicted-observed))
    for s in (0,1):
        for r in (11,12):
            compare('mix_switch',s,r,'mix_cal',3 if r%2 else 2,'mix_cal',1,3)
        for r in (13,22):
            compare('fir_long',s,r,'fir_cal',3 if r%2 else 4,'fir_cal',2,4)
        require(D['mat_phase_c',s,8][:-1]==D['mat_triple',s,8][:-1],'Eight-launch counters disagree')
        compare('mat_triple',s,31,'mat_phase_c',7,'mat_phase_c',6,8)
    save_csv('predictions.csv',predictions)
    table(predictions)
    require(all(v['error']==0 for v in predictions),'Prediction mismatch')
    for name,a,b in [('mix_switch',11,12),('mat_switch',19,20),('mat_slow',22,23)]:
        x,y=[t(name,1,r)-t(name,0,r) for r in (a,b)]
        require(x>0>y,'Missing reversal for '+name)
        print(f'{name}: R={a}  {x:+d} cycles,  R={b}  {y:+d} cycles')
    for r in (11,12):
        require(D['mix_switch',1,r][:-1]==D['mix_global',1,r][:-1], 'Split control changed')
    require(t('mix_global',1,11)<t('mix_global',0,11),'Global comparison failed')
    ''')
    md("""
    ## 6 · Save the capture
    Download the linked ZIP. The JSONL files contain hardware counters, sequence numbers and checked output digests. The CSV files separate per-trial data, summaries, differences and predictions. A new Run All creates a separate capture.
    """)
    code('''
    verdict=dict(status='PASS',images=len(ORDER),trials=len(records),words=512*len(records),
                 predictions=len(predictions),clock_mhz=sorted(set(x['clock_mhz'] for x in records)))
    (OUT/'verdict.json').write_text(json.dumps(verdict,indent=2))
    archive=shutil.make_archive(str(OUT),'zip',OUT)
    print('PASS  ·  11 images  ·  1,320 batches  ·  675,840 words  ·  10 predictions')
    display(FileLink(str(Path(archive).relative_to(ROOT))))
    ''')
    nb=dict(nbformat=4,nbformat_minor=5,metadata=dict(kernelspec=dict(name='python3',language='python',display_name='Python 3'),
        language_info=dict(name='python')),cells=cells)
    (folder/'KD240_CAL.ipynb').write_text(json.dumps(nb,indent=1,ensure_ascii=False)+'\n')

if __name__=='__main__':make(Path(sys.argv[1]))
