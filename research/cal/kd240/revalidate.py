"""Archive new routed evidence, then audit complete physical captures offline."""
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

from compare import review
from release import CASES, ROOT, digest, pack, require, verify, verify_reports

OUT = ROOT / 'results/cal/revalidation'
TAGS = [*CASES, 'mix_switch_off']
REPORTS = ['timing', 'route', 'utilization', 'drc']


def expected(tag):
    name = tag.removesuffix('_off')
    cfg = json.loads((ROOT / f'results/cal/kd240/expected/{name}.json').read_text())
    if name != tag:
        cfg['interval'] = False
        for rec in cfg['records'].values():
            rec['stats'][7] = 0
    return cfg


def collect(base, tag):
    require(tag in TAGS, tag)
    folder = base / tag
    stage = folder / 'inputs'
    row = verify(folder)
    log = (stage / 'console.log').read_text(errors='replace')
    require('write_bitstream completed successfully' in log and
            not re.search('^ERROR:|^CRITICAL WARNING:', log, re.M), tag+' console')
    require(json.loads((folder / 'expected.json').read_text()) == expected(tag), tag+' reference')
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp)
        pack(tag.removesuffix('_off'), fresh, not tag.endswith('_off'))
        files = ['cpu.hex','dma_cpu.hex','gpu.hex','expected.json','src/uma_axi.sv','src/kd240.tcl']
        files += [str(p.relative_to(fresh)) for p in (fresh/'src/rtl').rglob('*') if p.is_file()]
        for rel in files:
            require(digest(fresh/rel) == digest(stage/rel), tag+' '+rel)
        require(digest(stage/'expected.json') == digest(folder/'expected.json'), tag+' manifest')
        inputs = {rel:digest(stage/rel) for rel in sorted(files)}
    dst = OUT/'reports'/tag
    dst.mkdir(exist_ok=True, parents=True)
    for key in REPORTS:
        name = key+'.rpt'
        text = (folder/name).read_text()
        text = re.sub(r'(?m)^([| ]*Host\s*:) .*$', r'\1 [redacted]', text)
        (dst/name).write_text(text)
    require(verify_reports(dst) == verify_reports(folder), 'report export')
    meta = dict(image=tag, **row, hwh_sha256=digest(folder/'uma.hwh'),
                expected_sha256=digest(folder/'expected.json'))
    (dst/'build.json').write_text(json.dumps(dict(meta=meta,inputs=inputs),indent=2)+'\n')
    print(tag,row['WNS_ns'],row['WHS_ns'],row['LUT'],row['FF'],row['BRAM'],row['DSP'])


def audit_build(tag):
    folder = OUT/'reports'/tag
    record = json.loads((folder/'build.json').read_text())
    row = record['meta']
    require(row['image']==tag and 99990000<=row['HWH_Hz']<=100010000, tag+' handoff')
    require(all(row[k]==v for k,v in verify_reports(folder).items()),tag+' reports')
    cfg = expected(tag)
    require(hashlib.sha256(json.dumps(cfg,indent=1).encode()).hexdigest() == row['expected_sha256'],tag+' reference')
    return row


def audit_one(tag):
    row = audit_build(tag)
    cfg = expected(tag)
    with (OUT/'capture'/f'{tag}.jsonl').open() as f:
        meta = json.loads(next(f))
        require('KD240' in meta['board'] and meta['name']==tag and abs(meta['clock_mhz']-100)<.1,tag+' board')
        for key in ('bit_sha256','hwh_sha256','expected_sha256'):
            require(meta[key]==row[key] and len(row[key])==64,tag+' '+key)
        prev = {}
        for r in range(30):
            for c in range(2):
                for s in range(2):
                    t = json.loads(next(f))
                    split,cmd = s^(r%2),26+(c^(r%2))
                    rec = cfg['records'][f'{split}-{cmd}']
                    require([t['round'],t['split'],t['command'],t['reuse']]==[r+1,split,cmd,rec['reuse']],tag+' order')
                    require(t['before']==prev.get(split,t['before']) and
                            (t['after']-t['before'])%2**32==1,tag+' stale')
                    prev[split] = t['after']
                    words = b''.join(x.to_bytes(4,'little') for x in rec['expected'])
                    require(len(words)==2048 and t['words_sha256']==hashlib.sha256(words).hexdigest()
                            and t['stats']==rec['stats'],tag+' readback')
        require(not f.read(),tag+' extra data')
    return row


def partial_predictions():
    """Only check forecasts for which both calibration and target were captured."""
    data = {}
    for tag in ('mix_cal','mix_switch','fir_cal','fir_long'):
        with (OUT/'capture'/f'{tag}.jsonl').open() as f:
            next(f)
            for line in f:
                t = json.loads(line)
                data[tag,t['split'],t['reuse']] = t['stats']
    for split in (0,1):
        for r in (11,12):
            start = 2+r%2
            pred = data['mix_cal',split,start][0]+(r-start)*data['mix_cal',split,3][7]
            require(pred==data['mix_switch',split,r][0],'mixed forecast')
        for r in (13,22):
            start = 3 if r%2 else 4
            pred = data['fir_cal',split,start][0]+(r-start)//2*data['fir_cal',split,4][7]
            require(pred==data['fir_long',split,r][0],'FIR forecast')
    print('PASS 8 physical predictions across mixed and FIR workloads')


def audit(write=False, builds_only=False):
    require(__debug__,'Run without -O')
    rows = [audit_build(tag) for tag in TAGS]
    require(len({row['bit_sha256'] for row in rows})==len(TAGS),'duplicate bitstream')
    if not builds_only:
        for tag in TAGS:
            audit_one(tag)
        review([OUT/'capture'/f'{tag}.jsonl' for tag in CASES])
    a,b = [json.loads((OUT/'reports'/tag/'build.json').read_text())['inputs']
           for tag in ('mix_switch','mix_switch_off')]
    require(set(a)==set(b) and {k for k in a if a[k]!=b[k]}=={'expected.json','src/uma_axi.sv'},'counter pair')
    summary = OUT/'implementation.csv'
    if write:
        with summary.open('w') as f:
            w = csv.DictWriter(f,list(rows[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
    with summary.open() as f:
        require(list(csv.DictReader(f))==[{k:str(v) for k,v in row.items()} for row in rows],'summary')
    print('PASS',len(rows),'routed implementations')
    if not builds_only:
        print('PASS',len(rows)*120,'KD240 batches,',len(rows)*61440,'words')


if __name__=='__main__':
    if sys.argv[1]=='collect':
        for name in sys.argv[3:] or TAGS:
            collect(Path(sys.argv[2]),name)
    elif sys.argv[1]=='check':
        for name in sys.argv[2:]:
            print(name,audit_one(name)['WNS_ns'])
    elif sys.argv[1]=='archive':
        audit(builds_only=True)
        names = {p.stem for p in (OUT/'capture').glob('*.jsonl')}
        require(set(TAGS)-{'mat_phase_b','mat_phase_c'} <= names <= set(TAGS),'Unexpected capture set')
        for name in sorted(names):
            audit_one(name)
        print('Verified',len(names)*120,'batches. Missing:',sorted(set(TAGS)-names))
        partial_predictions()
        if names==set(TAGS):
            review([OUT/'capture'/f'{tag}.jsonl' for tag in CASES])
    elif sys.argv[1]=='builds':
        audit(write=True, builds_only=True)
    elif sys.argv[1] in ('summarize','audit'):
        audit(sys.argv[1]=='summarize')
    else:
        raise SystemExit('collect BUILD_DIR [TAG ...] | check TAG ... | builds | summarize | archive | audit')
