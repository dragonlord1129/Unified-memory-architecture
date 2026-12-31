"""Equalize only the two DMA return-address loads for each job.
The instruction used for padding is ADDI rd,rd,0. Uploads are unchanged.
"""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
CAL=HERE.parent
sys.path.insert(0,str(CAL/'v5'))
import odd
from firmware import RV

def address(p,rd,value,alternative):
    alt=RV()
    alt.li(rd,alternative)
    start=len(p.code)
    p.li(rd,value)
    for _ in range(len(alt.code)-(len(p.code)-start)):
        p.inc(rd,0)

def install():
    src=(CAL/'workload.py').read_text()
    orig='p.li(25,v);p.code.append(store(25,24,4*i))'
    assert src.count(orig)==1
    src=src.replace(orig,'''if down and i<2:
                address(p,25,v,v+4*(span-2*off))
            else:
                p.li(25,v)
            p.code.append(store(25,24,4*i))''')
    ns={'__file__':str(CAL/'workload.py'),'address':address}
    exec(compile(src,ns['__file__'],'exec'),ns)
    ns.update(shape=odd.shape,kernel=odd.kernel,reference=odd.reference)
    odd.program_original=odd.firmware.program
    odd.run.program=odd.firmware.program=ns['program']
install()
