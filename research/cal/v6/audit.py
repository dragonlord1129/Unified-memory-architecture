"""Audit the executed board capture against the implementation manifest and independent RTL oracle."""
from pathlib import Path
import json,hashlib,struct,csv,collections,sys
root=Path(__file__).resolve().parents[3]/'results/cal/v6'
def check(folder):
    manifest=json.loads((root/'manifest.json').read_text())
    assert set(manifest)=={'cal12','cross3_67','cross68_69'}
    clocks=set()
    times={}
    for tag,files in manifest.items():
        path=root/'routed'/tag
        cfg=json.loads((path/'expected.json').read_text())
        assert hashlib.sha256((path/'expected.json').read_bytes()).hexdigest()==files[tag+'.json']
        axi=json.loads((path/'axi.json').read_text())
        data=[json.loads(v) for v in (folder/(tag+'.jsonl')).read_text().splitlines()]
        head=data.pop(0)
        assert 'KD240' in head['board'] and abs(head['clock_mhz']-100)<.1 and head['sha256']==files and head['name']==tag
        clocks.add((head['pynq'],head['clock_mhz']))
        assert len(data)==120
        counts=collections.Counter()
        last={}
        for rec in data:
            s,c=rec['split'],rec['command']
            key=f'{s}-{c}'
            ref=cfg['records'][key]
            assert rec['reuse']==ref['reuse'] and rec['stats']==ref['stats'] and len(ref['stats'])==13
            assert rec['stats'][0]==axi[key] and rec['stats'][5]==320 and rec['stats'][11]==4*rec['reuse'] and rec['stats'][12]==cfg['id']
            assert rec['words_sha256']==hashlib.sha256(struct.pack('<320I',*ref['expected'])).hexdigest()
            assert rec['after']==(rec['before']+1)%2**32 and last.get(s,rec['before'])==rec['before']
            last[s]=rec['after']
            counts[rec['round'],key]+=1
            times[rec['reuse'],s]=rec['stats'][0]
        assert counts=={(i,k):1 for i in range(1,31) for k in cfg['records']}
    assert len(times)==12 and len(clocks)==1
    gap=lambda r:times[r,1]-times[r,0]
    rows=list(csv.DictReader((folder/'gaps.csv').open()))
    assert len(rows)==3
    for r,row in zip((67,68,69),rows):
        a=gap(3)+(r-3)*(gap(3)-gap(2))
        o=gap(3)+(r-3)*(gap(3)-gap(1))/2
        assert list(map(float,list(row.values())[:-1]))==[r,times[r,0],times[r,1],a,o,gap(r)]
        assert row['winner']==('DMA' if gap(r)<0 else 'Shared' if gap(r)>0 else 'Tie')
        print(r,times[r,0],times[r,1],a,o,gap(r))
    print('Verified 360 batches, 115200 words, 4680 status/counter values.',clocks)
if __name__=='__main__':check(Path(sys.argv[1]) if len(sys.argv)>1 else root/'capture')
