"""Audit JSONL captures and check cross-image predictions against physical counters."""
import json,sys,hashlib
from pathlib import Path
from collections import Counter
def compare(d):
    def row(name,s,r):return d[name,s,r]
    for s in (0,1):
        for r in (11,12):
            a=3 if r%2 else 2
            assert row('mix_cal',s,a)[0]+(r-a)*row('mix_cal',s,3)[7]==row('mix_switch',s,r)[0]
        for r in (13,22):
            a=3 if r%2 else 4
            assert row('fir_cal',s,a)[0]+(r-a)//2*row('fir_cal',s,4)[7]==row('fir_long',s,r)[0]
        assert row('mat_phase_c',s,8)[:-1]==row('mat_triple',s,8)[:-1]
        assert row('mat_phase_c',s,7)[0]+4*row('mat_phase_c',s,8)[7]==row('mat_triple',s,31)[0]
    for name,lo,hi in [('mix_switch',11,12),('mat_switch',19,20),('mat_slow',22,23)]:
        gaps=[row(name,1,r)[0]-row(name,0,r)[0] for r in (lo,hi)]
        assert gaps[0]>=0>gaps[1]
        print(name,lo,hi,gaps)
    assert row('mix_global',1,11)[0]<row('mix_global',0,11)[0]
    print('All cross-image predictions matched.')
def review(paths):
    ref=Path(__file__).resolve().parents[3]/'results/cal/kd240/expected'
    d={}
    for path in paths:
        with open(path) as f:
            meta=json.loads(next(f));name=meta['name']
            cfg=json.loads((ref/(name+'.json')).read_text())
            assert abs(meta['clock_mhz']-100)<=.1 and len(meta['bit_sha256'])==64
            counts=Counter()
            for line in f:
                a=json.loads(line)
                s=a['split'];r=a['reuse']
                x=cfg['records'][f"{s}-{a['command']}"]
                assert x['reuse']==r and a['stats']==x['stats']
                assert (a['after']-a['before'])%2**32==1
                assert a['words_sha256']==hashlib.sha256(b''.join(v.to_bytes(4,'little') for v in x['expected'])).hexdigest()
                d[name,s,r]=a['stats']
                counts[s,r]+=1
            assert len(counts)==4 and set(counts.values())=={30}
    assert len(d)==4*len(list(ref.glob('*.json'))),'Supply the complete capture set'
    compare(d)
if __name__=='__main__':review(sys.argv[1:])
