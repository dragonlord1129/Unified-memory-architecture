"""Generate matched scalar/accelerator firmware and an independent output oracle."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "programs"))
from build_demo import addi, beq, load, store

MARK = 0x1ff0
ROOT = Path(__file__).resolve().parents[1]


class RV:
    def __init__(self):
        self.code = []
        self.labels = {}
        self.fixups = []

    def li(self, rd, value):
        if value <= 2047:
            self.code.append(addi(rd, 0, value))
        else:
            self.li(rd, value // 2)
            self.alu(rd, rd, rd)
            if value % 2:
                self.inc(rd, 1)

    def alu(self, rd, a, b, funct=0):
        self.code.append(b << 20 | a << 15 | funct << 12 | rd << 7 | 0x33)

    def inc(self, rd, value):
        self.code.append(addi(rd, rd, value))

    def branch(self, a, b, label):
        self.fixups.append((len(self.code), a, b, label))
        self.code.append(0)

    def loop(self, count, reg, body):
        label = f'loop{len(self.code)}'
        self.li(reg, count)
        self.labels[label] = len(self.code)
        body()
        self.inc(reg, -1)
        self.branch(reg, 0, label+'end')
        self.branch(0, 0, label)
        self.labels[label+'end'] = len(self.code)

    def finish(self):
        for pc,a,b,label in self.fixups:
            self.code[pc] = beq(a,b,4*(self.labels[label]-pc))
        assert len(self.code) <= 1024
        return '@0\n'+''.join(f'{x:08x}\n' for x in self.code)


def stride_size(kernel):
    return 2 if kernel=='stride' else int(kernel.removeprefix('stride_'))

def layout(kernel, size):
    if size<=0:raise ValueError("positive size required")
    if kernel=='reduce':return size,size,1
    if kernel in ('add','dot'):
        padded = (size+15)//16*16
        return padded,padded,padded
    if kernel in ('mat4','mat16'): return size*size,size*size,size*size
    if kernel=='fir': return size+3,4,size
    if kernel=='xcorr': return (size//32+2)*34,9,size
    if kernel.startswith('stride'): return size,0,stride_size(kernel)*size
    raise ValueError(kernel)


def oracle(k,n):
    na,nb,nc=layout(k,n)
    a=[1+i%5 for i in range(na)]
    b=[1+i%3 for i in range(nb)]
    if k=='reduce':return [sum(x*y for x,y in zip(a,b)) & 0xffff]
    if k=='add':return [x+y for x,y in zip(a[:n],b[:n])]
    if k=='dot':return [x*y for x,y in zip(a[:n],b[:n])]
    if k.startswith('mat'):
        return [sum(a[r*n+j]*b[j*n+c] for j in range(n)) for r in range(n) for c in range(n)]
    if k=='fir':return [sum(a[i+j]*b[j] for j in range(4)) for i in range(n)]
    if k=='xcorr':
        # Valid 3x3 cross-correlation. Both firmware paths use unflipped row-major weights.
        return [sum(a[(r+y)*34+c+x]*b[3*y+x] for y in range(3) for x in range(3))
                for r in range(n//32) for c in range(32)]
    c=[1+i%5 for i in range(nc)]
    for i,x in enumerate(a):c[stride_size(k)*i]+=x
    return c


def cpu(k,n,mode, *, policy='legacy', traffic=1, reuse=1, offset=0, scratch_bank=0, residency="final", seed=None, vectors=None):
    if mode not in ('uma','split','dma','scalar','conservative','precise'):
        raise ValueError(mode)
    if policy not in ('legacy','status','control','read','write','mixed','useful'):
        raise ValueError(policy)
    if reuse < 1 or (reuse != 1 and (mode=='scalar' or k.startswith('stride'))):
        raise ValueError("Residency requires a stateless GPU kernel")
    if not 0 <= scratch_bank < 16 or not 1<=traffic<=16 or not 0<=offset<=15:
        raise ValueError("invalid traffic, bank, or offset")

    if residency not in ('final','visible','partial','fresh') or (residency!='final' and (k!='add' or n%16 or mode=='scalar')):
        raise ValueError("changing-input scenarios require a full-width accelerator addition")
    na,nb,nc=layout(k,n)
    b,c=offset+na,offset+na+nb
    assert 4*(c+nc)<=MARK
    p=RV()
    def fill(start,length,period):
        if length==0:return
        p.li(1,start*4);p.li(2,1);p.li(3,period+1)
        def word():
            p.code.append(store(2,1,0));p.inc(1,4);p.inc(2,1)
            label=f'fill{len(p.code)}'
            p.branch(2,3,label);p.branch(0,0,label+'end')
            p.labels[label]=len(p.code);p.li(2,1);p.labels[label+'end']=len(p.code)
        p.loop(length,4,word)
    if vectors is not None:
        if seed is not None or k not in ('add','dot') or len(vectors)!=2 or any(len(v)!=n for v in vectors):
            raise ValueError("explicit vectors require two matched add/multiply inputs")
        for base,vector,padded in zip((offset,b),vectors,(na,nb)):
            p.li(1,4*base)
            for value in list(vector)+[0]*(padded-n):
                if not 0<=value<=0xffffffff:raise ValueError("expected a 32-bit word")
                p.li(2,value);p.code.append(store(2,1,0));p.inc(1,4)
        fill(c,nc,5)
    elif seed is None:
        fill(offset,na,5);fill(b,nb,3);fill(c,nc,5)
    else:
        # Explicit initialized data is outside the timed interval. Keep ROM legal.
        if k not in ('add','dot') or n>64:raise ValueError("randomized vector ROM limit")
        import random
        values=random.Random(seed)
        p.li(1,4*offset)
        for _ in range(na+nb):
            p.li(2,values.randrange(1,32));p.code.append(store(2,1,0));p.inc(1,4)
        fill(c,nc,5)
    p.li(31,MARK)
    def mark(value):
        p.li(30,value);p.code.append(store(30,31,0))
    scratch = 0x1e00 + scratch_bank*4
    if policy in ('read','write','mixed','useful'):
        assert 4*(c+nc)<=scratch
        p.li(19,scratch)
        if policy=='useful':
            fill(scratch//4,16,5)
        else:
            p.li(20,7);p.code.append(store(20,19,0))
    mark(1)
    def copy(start,end,length):
        if mode=='dma':
            p.li(24,0x4010)
            for off,val in enumerate((start,end,length,1)):
                p.li(25,val);p.code.append(store(25,24,4*off))
            p.li(26,2)
            tag=f'dma{len(p.code)}';p.labels[tag]=len(p.code)
            p.code.append(load(25,24,12));p.branch(25,26,tag+'end');p.branch(0,0,tag)
            p.labels[tag+'end']=len(p.code)
            return
        p.li(1,start);p.li(2,end)
        def move():
            p.code.extend([load(6,1,0),store(6,2,0)]);p.inc(1,4);p.inc(2,4)
        p.loop(length,4,move)
    if mode=='scalar':
        # x10/x11 operands, x12 accumulator. Unsigned shift/add multiply
        # tests one multiplier bit per iteration; this core has no MUL or SRL.
        def mac():
            tag=f'mac{len(p.code)}'
            p.li(13,1);p.labels[tag]=len(p.code)
            p.alu(14,11,13,7);p.branch(14,0,tag+'skip');p.alu(12,12,10)
            p.labels[tag+'skip']=len(p.code)
            p.alu(13,13,13);p.alu(10,10,10);p.alu(14,11,13,2)
            p.branch(14,0,tag)
        p.li(1,offset*4);p.li(2,b*4);p.li(3,c*4)
        def point():
            p.li(12,0)
            if k in ('add','dot') or k.startswith('stride'):
                p.code.extend([load(10,1,0),load(11,3 if k.startswith('stride') else 2,0)])
                if k=='dot':mac()
                else:p.alu(12,10,11)
            else:
                for j in range(n if k.startswith('mat') else 4 if k=='fir' else 9):
                    ai=j if k!='xcorr' else (j//3)*34+j%3
                    bi=j*n if k.startswith('mat') else j
                    p.code.extend([load(10,1,4*ai),load(11,2,4*bi)]);mac()
            p.code.append(store(12,3,0));p.inc(3,4*stride_size(k) if k.startswith('stride') else 4)
            if not k.startswith('mat'):p.inc(1,4)
            if k in ('add','dot') or k.startswith('mat'):p.inc(2,4)
        if k=='reduce':
            p.li(12,0)
            def product():
                p.code.extend([load(10,1,0),load(11,2,0)])
                mac();p.inc(1,4);p.inc(2,4)
            p.loop(n,4,product)
            p.code.append(store(12,3,0))
        elif k.startswith('mat') or k=='xcorr':
            def row():
                p.li(2,b*4);p.loop(n if k.startswith('mat') else 32,5,point)
                p.inc(1,4*n if k.startswith('mat') else 8)
            p.loop(n if k.startswith('mat') else n//32,4,row)
        else:p.loop(n,4,point)
    else:
        if mode in ('split','dma'):
            if k in ('add','dot') and n!=na:
                copy(4*offset,0x2000+4*offset,n)
                copy(4*b,0x2000+4*b,n)
            else:
                copy(4*offset,0x2000+4*offset,(c+nc if k.startswith('stride') else c)-offset)
        if reuse>1:p.li(27,reuse)
        p.labels['launch']=len(p.code)
        p.li(8,0x4000);p.li(9,1);p.li(10,2);p.code.append(store(9,8,0))
        if policy=='useful':
            p.li(21,0)
            for i in range(16):
                p.code.append(load(20,19,i*4));p.alu(21,21,20)
            p.li(22,46)  # sum of three 1..5 periods plus 1
            p.branch(21,22,'checksum_ok')
            mark(4)  # testbench rejects failed checksum
            p.labels['checksum_ok']=len(p.code)
        p.labels['poll']=len(p.code)
        if policy=='legacy':p.code.append(load(9,0,0))
        if policy=='control':p.code.append(addi(9,0,0))
        if policy in ('read','write','mixed'):
            for i in range(traffic):
                writing=policy=='write' or (policy=='mixed' and i%2)
                p.code.append(store(20,19,0) if writing else load(20,19,0))
        p.code.append(load(9,8,4))
        p.branch(9,10,'done');p.branch(0,0,'poll')
        p.labels['done']=len(p.code)
        if mode in ('split','dma') and residency!='final':
            copy(0x2000+c*4,c*4,n)
        if reuse>1:
            p.inc(27,-1);p.branch(27,0,'last')
            if residency in ('partial','fresh'):
                # x27 counts remaining launches. Change every word of B.
                # Fresh also changes A. Overwrite the same host buffers in all modes.
                for base in ([b] if residency=='partial' else [offset,b]):
                    p.li(1,4*base)
                    def update():
                        p.code.append(store(27,1,0));p.inc(1,4)
                    p.loop(n,4,update)
                    if mode in ('split','dma'):copy(4*base,0x2000+4*base,n)
            p.branch(0,0,'launch')
            p.labels['last']=len(p.code)
        if mode in ('split','dma') and residency=='final':
            copy(0x2000+c*4,c*4,n if k in ('add','dot') else nc)
    mark(2)
    p.li(1,c*4)
    def read():p.code.append(load(6,1,0));p.inc(1,4)
    p.loop(n if k in ('add','dot') else nc,4,read)
    mark(3);p.labels['stop']=len(p.code);p.branch(0,0,'stop')
    return p.finish()


def gpu(k,n,offset=0):
    if offset and (k=='mat4' or (k in ('add','dot') and n==16)):
        raise ValueError("Fixed demonstration ROM does not support relocation")
    if k=='mat4':return (ROOT/'programs/gpu_mul.hex').read_text()
    if k in ('add','dot') and n==16:return (ROOT/f'programs/gpu_{k}.hex').read_text()
    na,nb,nc=layout(k,n)
    # The 4 warp boot PCs are fixed at 0,64,128,192. Jump to disjoint text.
    rom={};pc=256
    def op(code,d=0,a=0,b=0,imm=0):
        nonlocal pc
        if code in (6,7):imm+=offset
        rom[pc]=code<<28|d<<24|a<<20|b<<16|imm;pc+=1
    tiles=(nc if not k.startswith('stride') else n)//16
    for warp in range(4):
        rom[warp*64]=0x90000000|pc
        if k=='reduce' and warp==0:
            # Broadcast inputs, accumulate in a lane register, and emit one word.
            # The ISA lacks a cross-lane shuffle. All active lanes compute the same sum.
            op(0,3,0,0)
            for j in range(n):
                op(6,1,0,imm=j);op(6,2,0,imm=na+j);op(5,4,1,2);op(0,3,3,4)
            op(7,0,0,3,imm=na+nb)
        for tile in range(warp,tiles,4):
            i=tile*16
            if k in ('add','dot') or k.startswith('stride'):
                op(6,1,15,imm=i)
                if k.startswith('stride'):
                    step=stride_size(k)
                    # Generate lane * step once per tile by shift/add.
                    reg=15
                    for bit in bin(step)[3:]:
                        op(0,4,reg,reg);reg=4
                        if bit=='1':op(0,4,4,15)
                    op(6,2,reg,imm=na+step*i)
                    op(0,3,1,2);op(7,0,reg,3,na+step*i)
                else:
                    op(6,2,15,imm=na+i);op(5 if k=='dot' else 0,3,1,2)
                    op(7,0,15,3,na+nb+i)
            else:
                op(0,3,0,0)
                for j in range(n if k=='mat16' else 4 if k=='fir' else 9):
                    ai=i+j if k!='xcorr' else (i//32+j//3)*34+i%32+j%3
                    op(6,1,0 if k=='mat16' else 15,imm=ai)
                    op(6,2,15 if k=='mat16' else 0,imm=na+(j*n if k=='mat16' else j))
                    op(5,4,1,2);op(0,3,3,4)
                op(7,0,15,3,na+nb+i)
        op(10)
    assert pc<32768
    return ''.join(f'@{addr:04x} {v:08x}\n' for addr,v in sorted(rom.items()))
