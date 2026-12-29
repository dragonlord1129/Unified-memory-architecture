"""KD240 paired optical benchmark. Run next to optical.bit/hwh and arm_baseline.py."""
import ctypes as ct
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter_ns, monotonic
import numpy as np
import pynq
from pynq import Overlay, MMIO, Clocks
import arm_baseline as arm

def require(ok):
    if not ok:
        raise RuntimeError('Board, frame or transaction check failed')

def original(mm,x,h,bank):
    y=np.zeros((2,512),dtype=np.int64)
    counters=np.zeros(7,dtype=np.int64)
    for block in range(0,512,128):
        for tap in range(0,512,4):
            v=x[:,block+tap:block+tap+131]
            g=h[:,::-1][:,tap:tap+4]
            words=(np.column_stack((v[[0,1,0,1]],g[[0,1,1,0]])).ravel()&65535).astype(np.uint32)
            require(not mm.read(4)&1)
            seq=mm.read(48)
            mm.array[256:796]=words
            mm.write(0,bank)
            deadline=monotonic()+1
            while True:
                status=mm.read(4)
                if status&6: break
                if monotonic()>deadline: raise TimeoutError('FIR')
            require(status==2 and mm.read(44)==bank and mm.read(48)==(seq+1)%2**32)
            stats=[mm.read(8+4*i) for i in range(7)]
            require(stats[5]==512)
            raw=mm.array[512:1024].copy()
            require(raw.max()<=65535)
            rr,ii,ri,ir=raw.astype(np.int16).astype(np.int64).reshape(4,128)
            y[0,block:block+128]+=rr-ii
            y[1,block:block+128]+=ri+ir
            counters+=stats
    return arm.decode(y),y,540*512

def benchmark():
    model=Path('/proc/device-tree/model').read_text().strip('\0')
    require('KD240' in model)
    with tempfile.TemporaryDirectory() as tmp:
        so=tmp+'/frame.so'
        subprocess.run(['gcc','-Wall','-Werror','-O3','-shared','-fPIC','resident_frame.c','-o',so],check=True)
        run=ct.CDLL(so).run_frame
    data=np.ctypeslib.ndpointer(np.int64,flags='C_CONTIGUOUS')
    run.argtypes=[ct.c_void_p,ct.c_int,data,data,data,ct.POINTER(ct.c_uint32),ct.c_int]
    require(hashlib.sha256(Path('optical.bit').read_bytes()).hexdigest()==
            '1fea0d8e1e163f83f06921751b0b1d6faa1a385915305aec15707935e464606e')
    ol=Overlay(str(Path('optical.bit').resolve()),download=False)
    for i,name in enumerate(('uma_0','dma_0')):
        require(ol.ip_dict[name]['phys_addr']==0xa0000000+i*4096)
    ol.clock_dict[0].update(enable=1,divisor0=15,divisor1=1)
    ol.download()
    require(ol.is_loaded() and abs(Clocks.fclk0_mhz-100)<0.01)
    ports=[MMIO(0xa0000000+i*4096,4096) for i in range(2)]
    for i,mm in enumerate(ports):
        require(mm.read(36)==0x554d4103 and mm.read(40)==i)
    report=dict(model=model,pynq=pynq.__version__,mhz=float(Clocks.fclk0_mhz),
                bit=hashlib.sha256(Path('optical.bit').read_bytes()).hexdigest(),samples=[])
    methods=['arm','python_uma','native_uma','python_overlap','native_overlap','grouped_uma','grouped_overlap']
    rng=np.random.default_rng(20261229)
    h=np.ascontiguousarray(arm.hq)
    optical=arm.xq.copy()
    for frame in range(-2,24):
        x=optical.copy() if frame==0 else rng.integers(-64,65,(2,1023),dtype=np.int64)
        arm.xq=x
        ref=arm.fixed()[1]
        require(4*abs(x).max()*abs(h).max()<32768)
        digest=hashlib.sha256(ref.astype('<i8').tobytes()).hexdigest()
        if frame==0: require(digest=='7c3a77e5ca0c6ef95685df37fbc97e93346503875be734190cab5816880fca8c')
        times={}
        for method in rng.permutation(methods).tolist():
            split=int(method.endswith('overlap'))
            mm=ports[split]
            bank=26+split
            before=mm.read(48)
            t=perf_counter_ns()
            if method=='arm':
                z,y=arm.fixed()
                writes=0
            elif method.startswith('python'):
                z,y,writes=original(mm,x,h,bank)
            else:
                y=np.empty_like(ref)
                count=ct.c_uint32()
                rc=run(mm.array.ctypes.data,bank,x,h,y,ct.byref(count),int(method.startswith('grouped')))
                if rc: raise RuntimeError(('native FIR',rc))
                z=arm.decode(y)
                writes=count.value
            ns=perf_counter_ns()-t
            require((mm.read(48)-before)%2**32==(0 if method=='arm' else 512))
            np.testing.assert_array_equal(y,ref)
            times[method]=dict(ns=ns,writes=writes)
        if frame>=0: report['samples'].append(dict(frame=frame,sha256=digest,times=times))
    Path('frame_result.json').write_text(json.dumps(report,indent=2)+'\n')
    print({m:np.median([a['times'][m]['ns'] for a in report['samples']])/1e6 for m in methods})

if __name__=='__main__': benchmark()
