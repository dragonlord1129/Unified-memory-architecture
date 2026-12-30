"""Offline audit of the four-image KD240 campaign, including the two new routed designs."""
from pathlib import Path
from collections import Counter
import csv, hashlib, json, struct, sys
from study import OUT, HERE
sys.path.insert(0,str(HERE.parent/'kd240'))
from release import verify_reports

CAPTURE = OUT/'capture'


def audit():
    if not __debug__:
        raise RuntimeError('Enable assertions')
    with (OUT/'implementation.csv').open() as f:
        impl={a['image']:a for a in csv.DictReader(f)}
    manifest=json.loads((CAPTURE/'manifest.json').read_text())
    assert set(manifest)==set(impl)=={'fir_cal','fir_long','matrix','image'}
    measured=[]
    by_command={}
    for tag, hashes in manifest.items():
        cfgpath=CAPTURE/(tag+'.json')
        cfg=json.loads(cfgpath.read_text())
        assert hashes[tag+'.json']==hashlib.sha256(cfgpath.read_bytes()).hexdigest()
        assert hashes[tag+'.bit']==impl[tag]['bit_sha256']
        if tag in ('matrix','image'):
            folder=OUT/'routed'/tag
            assert (folder/'expected.json').read_bytes()==cfgpath.read_bytes()
            assert {k:r['stats'][0] for k,r in cfg['records'].items()}==json.loads((folder/'axi.json').read_text())
            for key,value in verify_reports(folder).items():
                assert str(value)==impl[tag][key],(tag,key,value)
        lines=(CAPTURE/(tag+'.jsonl')).read_text().splitlines()
        meta=json.loads(lines[0])
        assert meta['name']==tag and 'KD240' in meta['board'] and meta['clock_mhz']==99.999
        assert meta['pynq']=='3.0.1' and meta['sha256']==hashes
        rounds=Counter()
        last={}
        for raw in lines[1:]:
            x=json.loads(raw)
            split,code=x['split'],x['command']
            key=f'{split}-{code}'
            rec=cfg['records'][key]
            assert (x['after']-x['before'])%2**32==1 and x['stats']==rec['stats']
            assert last.get(split,x['before'])==x['before']
            last[split]=x['after']
            assert len(x['stats'])==13 and x['stats'][5]==512 and x['reuse']==rec['reuse']
            assert hashlib.sha256(struct.pack('<512I',*rec['expected'])).hexdigest()==x['words_sha256']
            rounds[key,x['round']]+=1
            if x['round']==1:
                by_command[tag,split,code]=x
                measured.append(dict(image=tag,architecture='D' if split else 'G' if code&128 else 'P',
                    priority='control' if split else 'CPU' if code&64 else 'alternating',
                    R=x['reuse'],cycles=x['stats'][0],cpu_wait=x['stats'][8],gpu_wait=x['stats'][9],
                    joint=x['stats'][10],period=x['stats'][7],rounds=30))
        assert rounds==Counter((key,r) for key in cfg['records'] for r in range(1,31))
    assert len(measured)==28
    with (CAPTURE/'gaps.csv').open() as f:
        gaps=list(csv.reader(f))[1:]
    expected=[]
    for (tag,s,cmd),x in sorted(by_command.items()):
        if s:continue
        a=x['stats'][0]
        d=by_command[tag,1,cmd&63]['stats'][0]
        expected.append(list(map(str,[tag,x['reuse'],'CPU first' if cmd&64 else 'Alternating',
            'Global' if cmd&128 else 'Precise',a,d,d-a,'Shared' if a<d else 'DMA' if d<a else 'Tie'])))
    assert sorted(gaps)==sorted(expected)
    for s in (0,1):
        a=by_command['fir_cal',s,26]['stats']
        b=by_command['fir_cal',s,27]['stats']
        assert a[0]+5*b[7]==by_command['fir_long',s,26]['stats'][0]
    print('PASS 28 conditions, 840 batches, 430080 words, 20 shared/DMA gaps and both routed reports')
    return measured


if __name__=='__main__':
    rows=audit()
    if sys.argv[1:]==['save']:
        with (CAPTURE/'measured.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    else:
        with (CAPTURE/'measured.csv').open() as f:
            assert list(csv.DictReader(f))==[{k:str(v) for k,v in x.items()} for x in rows]
