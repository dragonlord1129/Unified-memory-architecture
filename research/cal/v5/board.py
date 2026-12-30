"""Executed as a notebook cell on the KD240. The notebook embeds trial() and the hashes."""
import time, hashlib, json, random, csv, struct, os
from pathlib import Path
from collections import Counter
import pynq
from pynq import Overlay, MMIO, Clocks
from IPython.display import HTML,display
root=Path(DATA_DIR).expanduser() if DATA_DIR else Path.cwd()
if not DATA_DIR and not (root/'manifest.json').exists():
    for base in [Path('/root/jupyter_notebooks'),Path('/home/xilinx/jupyter_notebooks')]:
        candidate=base/'KD240_Phase_v5'
        if (candidate/'manifest.json').is_file():
            root=candidate
            break
if not (root/'manifest.json').is_file():
    raise FileNotFoundError('Set DATA_DIR to the extracted KD240_Phase_v5 directory in the first cell.')
os.chdir(root)
root=Path.cwd()
def require(ok,what):
    if not ok:raise RuntimeError(what)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
model=Path('/proc/device-tree/model').read_text().strip(chr(0))
require('KD240' in model,'KD240 only')
for name,files in images.items():
    for file,h in files.items():require(digest(root/file)==h,'Invalid overlay file '+file)
print(model,'| PYNQ',pynq.__version__,'| Verified',len(images),'images')
def run_image(name):
    b=root/(name+'.bit')
    d=json.loads((root/(name+'.json')).read_text())
    o=Overlay(str(b),download=False)
    for i,ip in enumerate(['uma_0','dma_0']):
        require(o.ip_dict[ip]['phys_addr']==0xa0000000+4096*i,'AXI address mismatch')
    o.clock_dict[0].update(enable=1,divisor0=15,divisor1=1)
    o.download()
    require(o.is_loaded(),'Download failed')
    mhz=float(Clocks.fclk0_mhz)
    require(abs(mhz-100)<.1,'Incorrect clock')
    ports=[MMIO(0xa0000000+4096*i,4096) for i in range(2)]
    rng=random.Random(311)
    keys=sorted(d['records'])
    data=[]
    with (results/(name+'.jsonl')).open('x') as stream:
        print(json.dumps(dict(name=name,board=model,pynq=pynq.__version__,clock_mhz=mhz,sha256=images[name])),file=stream)
        for rep in range(30):
            rng.shuffle(keys)
            for key in keys:
                split,cmd=map(int,key.split('-'))
                start=time.perf_counter_ns()
                record=trial(ports[split],split,cmd,d)
                record.update(round=rep+1,host_ns=time.perf_counter_ns()-start)
                print(json.dumps(record),file=stream,flush=True)
                data.append(record)
    for key in keys:
        s,c=map(int,key.split('-'))
        assert len([a for a in data if (a['split'],a['command'])==(s,c)])==30
    print(name,'PASS',len(data),'batches,',512*len(data),'words at',mhz,'MHz')
    return {(a['split'],a['command']):a['stats'] for a in data}
