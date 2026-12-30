"""Verify a downloaded KD240 capture ZIP next to the matching four-image kit."""
import sys,zipfile,json,hashlib,struct
from collections import Counter
from pathlib import Path
def digest(b):return hashlib.sha256(b).hexdigest()
def check(ok,msg):
    if not ok:raise ValueError(msg)
def verify(directory,file,allow_previous=False):
    images=json.loads((directory/'manifest.json').read_text())
    with zipfile.ZipFile(file) as z:
        check(z.testzip() is None,'zip CRC')
        tags={n[:-6] for n in z.namelist() if n.endswith('.jsonl')}
        check(tags and tags.issubset(images),'unknown image')
        check(allow_previous or tags in ({'image'},set(images)),'expected image-only or full capture')
        for tag in sorted(tags):
            for path,h in images[tag].items():check(digest((directory/path).read_bytes())==h,path)
            cfg=json.loads((directory/(tag+'.json')).read_text())
            rows=list(map(json.loads,z.read(tag+'.jsonl').splitlines()))
            meta=rows.pop(0)
            check(meta['name']==tag and meta['sha256']==images[tag],tag+' mismatched build')
            check('KD240' in meta['board'] and abs(meta['clock_mhz']-100)<.1,'board or clock')
            seen=Counter();last={}
            for x in rows:
                s=x['split'];key=f"{s}-{x['command']}"
                before=x['before'];after=x['after'];rec=cfg['records'][key]
                check((after-before)%2**32==1 and last.get(s,before)==before,'stale result')
                last[s]=after
                check(rec['stats']==x['stats'] and rec['reuse']==x['reuse'],key+' counters')
                check(digest(struct.pack('<512I',*rec['expected']))==x['words_sha256'],key+' readback')
                seen[key,x['round']]+=1
            check(seen==Counter((k,r) for k in cfg['records'] for r in range(1,31)),'missing or duplicate trial')
            print(tag,'PASS',len(rows),'batches,',512*len(rows),'output words')
if __name__=='__main__':verify(Path(__file__).resolve().parent,sys.argv[1])
