"""Run on the KD240 with the matching generated uma.bit, uma.hwh and expected.json."""
import json,hashlib,time,sys
from pathlib import Path
def trial(ip,split,cmd,cfg):
    rec=cfg['records'][f'{split}-{cmd}']
    if ip.read(0x24)!=0x43414c01 or ip.read(0x28)!=split or ip.read(0x48)!=cfg['id']:
        raise RuntimeError('Wrong peripheral, architecture or image')
    if ip.read(4)&1:raise RuntimeError('Peripheral busy')
    before=ip.read(0x30)
    ip.write(0,cmd)
    end=time.monotonic()+3
    while True:
        s=ip.read(4)
        if s&4:raise RuntimeError(f'Hardware fault: {s:#x}')
        if s==2:break
        if time.monotonic()>end:raise TimeoutError('Batch timeout')
    after=ip.read(0x30)
    if (after-before)%2**32!=1 or ip.read(0x2c)!=cmd:raise RuntimeError('Stale batch')
    stats=[ip.read(i) for i in (*range(8,36,4),*range(52,76,4))]
    words=[ip.read(0x800+4*i) for i in range(512)]
    if stats!=rec['stats']:raise RuntimeError((stats,rec['stats']))
    if words!=rec['expected']:raise RuntimeError('Readback mismatch')
    return dict(split=split,command=cmd,reuse=rec['reuse'],before=before,after=after,stats=stats,
                words_sha256=hashlib.sha256(b''.join(int(v).to_bytes(4,'little') for v in words)).hexdigest())
def main():
    import pynq
    from pynq import Overlay, MMIO, Clocks
    model=Path('/proc/device-tree/model').read_text().rstrip(chr(0))
    if 'KD240' not in model: raise RuntimeError(model)
    path=Path(__file__).resolve().parent
    cfg=json.loads((path/'expected.json').read_text())
    bit=path/'uma.bit'
    overlay=Overlay(str(bit),download=False)
    for i,name in enumerate(('uma_0','dma_0')):
        if overlay.ip_dict[name]['phys_addr']!=0xa0000000+4096*i:
            raise RuntimeError('Unexpected peripheral address')
    overlay.clock_dict[0].update(enable=1,divisor0=15,divisor1=1)
    overlay.download()
    if not overlay.is_loaded():raise RuntimeError('Overlay is not active')
    mhz=float(Clocks.fclk0_mhz)
    if abs(mhz-100)>.1:raise RuntimeError(f'Check PL clock: {mhz}')
    ports=[MMIO(0xa0000000+4096*i,4096) for i in range(2)]
    tag=cfg['name']+('_off' if cfg.get('interval') is False else '')
    log=path/f"{tag}-{time.time_ns()}.jsonl"
    with log.open('x') as f:
        print(json.dumps(dict(name=tag,board=model,pynq=pynq.__version__,clock_mhz=mhz,
                              hwh_sha256=hashlib.sha256((path/'uma.hwh').read_bytes()).hexdigest(),
                              expected_sha256=hashlib.sha256((path/'expected.json').read_bytes()).hexdigest(),bit_sha256=hashlib.sha256(bit.read_bytes()).hexdigest())),file=f)
        for r in range(30):
            for c in range(2):
                for s in range(2):
                    i=s^(r%2)
                    record=trial(ports[i],i,26+(c^(r%2)),cfg)
                    record['round']=r+1
                    print(json.dumps(record),file=f,flush=True)
    print('PASS 120 batches, 61440 outputs',log)
if __name__=='__main__':main()
