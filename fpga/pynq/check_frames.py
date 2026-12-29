"""Replay input generation and audit the paired KD240 frame benchmark offline."""
import json
from pathlib import Path
import hashlib
import numpy as np
import arm_baseline as arm

OUT=Path(__file__).resolve().parents[2]/'results/cal/revalidation'
METHODS=['arm','python_uma','native_uma','python_overlap','native_overlap','grouped_uma','grouped_overlap']


def audit(report, methods):
    if ('KD240' not in report['model'] or abs(report['mhz']-100)>.01 or
        report['bit']!='1fea0d8e1e163f83f06921751b0b1d6faa1a385915305aec15707935e464606e'):
        raise ValueError('Board or image')
    rng=np.random.default_rng(20261229)
    samples=report['samples']
    if len(samples)!=24: raise ValueError('Frame count')
    for i in range(-2,24):
        x=arm.xq if i==0 else rng.integers(-64,65,(2,1023),dtype=np.int64)
        order=rng.permutation(methods).tolist()
        if i<0: continue
        def conv(a,b): return np.convolve(x[a],arm.hq[b],'valid')
        y=np.stack([conv(0,0)-conv(1,1),conv(0,1)+conv(1,0)])
        row=samples[i]
        if (row['frame']!=i or row['sha256']!=hashlib.sha256(y.astype('<i8').tobytes()).hexdigest()
            or list(row['times'])!=order):
            raise ValueError('Inputs or method order')
        # Independent tile matrix and adjacent-word differences.
        offsets=np.repeat(np.arange(0,512,128),128)+np.tile(np.arange(0,512,4),4)
        taps=np.tile(np.arange(0,512,4),4)
        windows=np.lib.stride_tricks.sliding_window_view(x,131,axis=1)[:,offsets,:]
        coefs=np.lib.stride_tricks.sliding_window_view(arm.hq[:,::-1],4,axis=1)[:,taps,:]
        seq=np.concatenate((windows,coefs),axis=2)
        def changed(matrix): return 540+2*np.count_nonzero(matrix[:,1:]!=matrix[:,:-1])
        writes={'arm':0,'python':512*540,'native':changed(seq),
                'grouped':changed(seq[:,np.argsort(offsets,kind='stable')])}
        for name,data in row['times'].items():
            if data['ns']<=0 or data['writes']!=writes[name.split('_')[0]]:
                raise ValueError((i,name,data,writes))
    return {m:np.array([[s['times'][m][k] for k in ('ns','writes')] for s in samples]) for m in methods}


if __name__=='__main__':
    audit(json.loads((OUT/'pilot.json').read_text()),METHODS[:5])
    data=audit(json.loads((OUT/'frames.json').read_text()),METHODS)
    for name,v in data.items():
        print(name,'median ms, writes',np.median(v[:,0])/1e6,np.median(v[:,1]))
    idx=np.random.default_rng(29).integers(24,size=(20000,24))
    for a,b in [('python_uma','grouped_uma'),('native_uma','grouped_uma'),
                ('python_overlap','grouped_overlap'),('grouped_overlap','grouped_uma')]:
        diff=(data[a][:,0]-data[b][:,0])/1e6
        print(a,'minus',b,'paired median ms',np.median(diff),
              '95% bootstrap interval',np.percentile(np.median(diff[idx],axis=1),[2.5,97.5]))
