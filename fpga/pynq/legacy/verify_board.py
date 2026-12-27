"""Run the fixed UMA overlay on a KD240 and preserve raw hardware readback."""
from pathlib import Path
import hashlib, json, sys
import pynq
from pynq import Overlay, MMIO, Clocks
from time import monotonic

root = Path(__file__).resolve().parent
model = Path('/proc/device-tree/model').read_bytes().rstrip(b'\0').decode()
assert 'KD240' in model
gold = [int(x,16) for x in (root/'gold.hex').read_text().split()]
oracle = [sum((1+17*j+i+k)*(2+j+k) for k in range(4)) & 65535
          for j in range(4) for i in range(128)]
assert gold == oracle
ol = Overlay(str(root/'uma.bit'), download=False)
ip = ol.ip_dict['uma_0']
print(model, pynq.__version__, hex(ip['phys_addr']), ip['addr_range'], flush=True)
assert ip['phys_addr']==0xa0000000 and ip['addr_range']==4096
if sys.argv[1:] != ['--program']:
    sys.exit(0)
ol.download()
print("Clock after download", Clocks.fclk0_mhz, flush=True)
Clocks.fclk0_mhz = 100.0
if abs(Clocks.fclk0_mhz - 100) > 0.01:
    raise RuntimeError("Unexpected PL0 rate")
print('loaded', ol.is_loaded(), 'MHz', Clocks.fclk0_mhz, flush=True)
assert ol.is_loaded()
mm = MMIO(ip['phys_addr'],4096)
ident = mm.read(0x24)
print('ID',hex(ident),'status',hex(mm.read(4)),flush=True)
assert ident == 0x554d4101 and mm.read(0x28)==0
report = dict(board=model,pynq=pynq.__version__,frequency_mhz=Clocks.fclk0_mhz,
              bit_sha256=hashlib.sha256((root/'uma.bit').read_bytes()).hexdigest(),runs=[])
for iteration in range(3):
    assert not mm.read(4)&1
    mm.write(0,1)
    deadline = monotonic()+2
    while True:
        status=mm.read(4)
        if status&6 or monotonic()>deadline: break
    stats = {name:mm.read(8+i*4) for i,name in enumerate(
        ['cycles','gpu_cycles','dma_cycles','overlap_cycles','dma_words','count','total'])}
    print(iteration+1, 'status',hex(status), stats,flush=True)
    assert status==2 and stats['count']==512
    samples=[mm.read(0x800+i*4) for i in range(512)]
    errors=[i for i,x in enumerate(samples) if x!=gold[i]]
    print('matched',512-len(errors),'first mismatches',errors[:10],flush=True)
    report['runs'].append(dict(stats=stats,status=status,samples=samples,mismatches=errors))
    (root/'hardware.json').write_text(json.dumps(report,indent=2)+'\n')
    assert not errors and stats['cycles']==2839
