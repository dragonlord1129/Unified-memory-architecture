"""Dependent streams. All arithmetic is on the ring of 16-bit words."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from firmware import RV, MARK, load, store, ROOT

def shape(k,n):
    assert n%16==0 and n>=32
    if k=='mat': assert n==256
    assert k in ('mat','affine','quad','stencil','fir','mix','shuffle','coupled')
    return n+(16 if k in ('stencil','fir','mix') else n)

def reference(k,x,w):
    n=len(x)
    if k=='shuffle':
        y=[x[(i+48)%n]+w[i] for i in range(n)]
    elif k=='coupled':
        y=[a+2*x[(i+16)%n]*x[(i-16)%n]+w[i] for i,a in enumerate(x)]
    elif k=='affine': y=[3*a+b for a,b in zip(x,w)]
    elif k=='quad': y=[2*a*a+a+b for a,b in zip(x,w)]
    elif k=='mat':
        y=[sum(x[16*i+t]*w[t*16+j] for t in range(16))
           for i in range(16) for j in range(16)]
    elif k=='mix':
        y=[x[i]+w[0]*x[(i+16)%n]+x[(i+32)%n]*x[i] for i in range(n)]
    else:
        # Sixteen independent 1-D periodic signals in interleaved order.
        offsets=(-1,0,1) if k=='stencil' else (0,1,2,3)
        y=[sum(w[t]*x[(i+16*j)%n] for t,j in enumerate(offsets)) for i in range(n)]
    return [v%65536 for v in y]

def kernel(k,n):
    span=shape(k,n)
    pc=256
    rom={}
    def op(code,d=0,a=0,b=0,imm=0):
        nonlocal pc
        rom[pc]=(code<<28)|(d<<24)|(a<<20)|(b<<16)|imm
        pc+=1
    def read(r,i,scalar=False):
        op(6,r,0 if scalar else 15,imm=i)
    for warp in range(4):
        rom[64*warp]=0x90000000|pc
        for i in range(warp*16,n,64):
            if k=='shuffle':
                read(1,(i+48)%n);read(2,n+i);op(0,3,1,2)
            elif k=='coupled':
                read(1,i);read(2,(i+16)%n);read(4,(i-16)%n);read(5,n+i)
                op(5,6,2,4);op(0,6,6,6);op(0,3,1,6);op(0,3,3,5)
            elif k in ('affine','quad'):
                read(1,i);read(2,n+i)
                if k=='quad':
                    op(5,3,1,1);op(0,3,3,3);op(0,3,3,1)
                else:
                    op(0,3,1,1);op(0,3,3,1)
                op(0,3,3,2)
            elif k=='mix':
                read(1,i);read(2,(i+16)%n);read(3,(i+32)%n);read(4,n,True)
                op(5,5,2,4);op(5,6,1,3);op(0,3,1,5);op(0,3,3,6)
            else:
                op(0,3)
                for t in range({'mat':16,'fir':4,'stencil':3}[k]):
                    if k=='mat':
                        read(1,i+t,True);read(2,n+16*t)
                    else:
                        read(1,(i+16*(t-int(k=='stencil')))%n)
                        read(2,n+t,True)
                    op(5,4,1,2);op(0,3,3,4)
            op(7,0,15,3,span+i)
        op(10)
    assert pc<32768
    return ''.join(f'@{a:04x} {v:08x}\n' for a,v in sorted(rom.items()))

def program(k,n,jobs,reuse,blocks,split,pattern='seq'):
    span=shape(k,n)
    pitch=span+n
    assert jobs*pitch<=1920 and 2*pitch<=2048 and 1<=reuse<=256
    p=RV()
    gold=[]
    def fill(start,count,value):
        p.li(1,4*start);p.li(2,value)
        def word():
            p.code.append(store(2,1,0));p.inc(1,4);p.inc(2,1)
        p.loop(count,3,word)
    for j in range(jobs):
        base=j*pitch
        fill(base,n,1+17*j)
        seed=2+2*j if k in ("mix","stencil","fir") else 2+j
        fill(base+n,span-n,seed)
        x=list(range(1+17*j,1+17*j+n))
        w=list(range(seed,seed+span-n))
        if k=='fir':
            w[0]+=1
            p.li(1,4*(base+n));p.li(2,w[0]);p.code.append(store(2,1,0))
        # Break the singular ramp matrix and keep its determinant odd.
        if k=='mat':
            p.li(1,4*(base+n));p.li(2,3+j)
            def diagonal():
                p.code.append(store(2,1,0));p.inc(1,68);p.inc(2,17)
            p.loop(16,3,diagonal)
            for i in range(16):w[17*i]+=1
        states=set()
        for r in range(reuse):
            x=reference(k,x,w)
            assert tuple(x) not in states, (k,n,j,r)
            states.add(tuple(x))
            gold.extend(x)
    def mark(v):
        p.li(30,v);p.code.append(store(30,31,0))
    def wait(reg,off):
        label=f'wait{len(p.code)}'
        p.labels[label]=len(p.code)
        p.code.append(load(9,reg,off));p.branch(9,10,label+'end')
        p.branch(0,0,label);p.labels[label+'end']=len(p.code)
    final=span if reuse%2 else 0
    def copy(j,down=False):
        off=final if down else 0
        host=4*(j*pitch+off)
        device=8192+4*((j%2)*pitch+off)
        src,dst=(device,host) if down else (host,device)
        for i,v in enumerate((src,dst,n if down else span,1)):
            p.li(25,v);p.code.append(store(25,24,4*i))
        wait(24,12)
    # Independent scratch table, disjoint from the input, checksum and marker.
    # Restart each job at the same prefix, including calibration firmware.
    burst=pattern.startswith('burst')
    if burst:
        import random
        assert reuse<=40 and blocks>0
        rng=random.Random(int(pattern[5:]))
        p.li(26,1936*4)
        for i in range(40):
            p.li(28,rng.randrange(2))
            p.code.append(store(28,26,4*i))
        pattern='stride'
    step=pattern=='step'
    if step:pattern='seq'
    triple=pattern=='triple'
    alternating=pattern in ('alternate','triple')
    if alternating:pattern='seq'
    indices={'seq':range(16),'hot':[3]*16,'stride':[(5*t+7)%16 for t in range(16)]}[pattern]
    def finish():
        if blocks:
            p.li(21,0)
            def reduce():
                for i in indices:
                    p.code.append(load(20,19,4*i));p.alu(21,21,20)
            if burst:
                # A load-dependent branch chooses b or 3b+2 checksum blocks.
                p.code.append(load(28,26,0));p.inc(26,4)
                p.li(14,blocks);p.li(22,136*blocks)
                tag=f'light{len(p.code)}'
                p.branch(28,0,tag)
                p.li(14,3*blocks+2);p.li(22,136*(3*blocks+2))
                p.labels[tag]=len(p.code)
            if alternating or step or burst:
                # RV.loop normally emits a constant ADDI for its trip count.
                at=len(p.code)
                p.loop(blocks,23,reduce)
                p.code[at]=(14<<15)|(23<<7)|0x33  # ADD x23,x14,x0
            else:
                p.loop(blocks,23,reduce)
            label=f'ok{len(p.code)}'
            p.branch(21,22,label);mark(4);p.labels[label]=len(p.code)
        wait(8,4)
    if blocks:
        fill(1920,16,1)
        p.li(19,7680);p.li(22,sum(i+1 for i in indices)*blocks)
    p.li(8,0x4000);p.li(10,2);p.li(24,0x4010);p.li(31,MARK)
    p.li(12,((span//16)<<12)|((n//16)<<20))
    if alternating:
        assert 0<blocks<100
        if not triple:
            p.li(15,3*blocks+1);p.li(16,136*(3*blocks+1))
    mark(1)
    for j in range(jobs):
        if burst:p.li(26,1936*4)
        if step:
            p.li(28,9);p.li(29,1)
        if alternating or step:
            p.li(14,blocks);p.li(22,136*blocks)
            if triple:
                p.li(15,2*blocks+1);p.li(16,136*(2*blocks+1))
                p.li(17,3*blocks+2);p.li(18,136*(3*blocks+2))
        if split and j==0:copy(j)
        p.li(11,1+pitch*(j%2 if split else j))
        p.alu(13,11,11);p.alu(13,13,12)
        p.code.append(store(11,8,0))
        if split:
            if j:copy(j-1,True)
            if j+1<jobs:copy(j+1)
        finish()
        if reuse>1:
            def resident():
                if step:
                    p.inc(29,1)
                    tag=f'step{len(p.code)}'
                    p.branch(29,28,tag);p.branch(0,0,tag+'end')
                    p.labels[tag]=len(p.code)
                    p.li(14,3*blocks+2);p.li(22,136*(3*blocks+2))
                    p.labels[tag+'end']=len(p.code)
                elif triple:
                    for a,c,e in [(14,15,17),(22,16,18)]:
                        p.alu(7,a,0);p.alu(a,c,0);p.alu(c,e,0);p.alu(e,7,0)
                elif alternating:
                    # Alternate b and 2b+1 blocks and the corresponding oracle.
                    for dst,src in [(14,15),(22,16)]:
                        p.code.append((1<<30)|(dst<<20)|(src<<15)|(dst<<7)|0x33)
                # x11 <- (normal + swapped) - x11, using SUB.
                p.code.append((1<<30)|(11<<20)|(13<<15)|(11<<7)|0x33)
                p.code.append(store(11,8,0))
                finish()
            p.loop(reuse-1,27,resident)
        if split and j==jobs-1:copy(j,True)
    mark(2)
    for j in range(jobs):
        p.li(1,4*(j*pitch+final))
        def read():
            p.code.append(load(6,1,0));p.inc(1,4)
        p.loop(n,4,read)
    mark(3)
    p.labels['stop']=len(p.code);p.branch(0,0,'stop')
    return p.finish(),kernel(k,n),gold,pitch,span
