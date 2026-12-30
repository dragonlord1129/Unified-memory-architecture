"""Two real-input tile filters and independent reference. All offsets in words."""
from pathlib import Path
import random,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from workload import RV,MARK,load,store,ROOT
from build_demo import addi
OUT=ROOT/'results/cal/v5'
PIX=list(map(int,(HERE/'pixels.txt').read_text().split()))
assert len(PIX)==512
# Periodic vertical edge enhancement and a sparse asymmetric three-tap filter.
FILTERS={'sharp':((-1,0,1),(-1,3,-1)), 'sparse':((0,-2,-5),(3,2,-4))}
board_cases=[('sharp',256,2,13,9,'bands'),('sharp',256,2,23,2,'rng137')]
def reference(k,x):
    h=len(x)//16
    y=[]
    for r in range(h):
        def pixel(off,c):return x[((r+off)%h)*16+c]
        for col in range(16):
            if k=='sharp':v=3*pixel(0,col)-pixel(-1,col)-pixel(1,col)
            else:v=3*pixel(0,col)+2*pixel(-2,col)-4*pixel(-5,col)
            y.append(v%65536)
    return y
def device(k,n):
    pc=256;rom={}
    def op(code,d=0,a=0,b=0,imm=0):
        nonlocal pc
        rom[pc]=(code<<28)|(d<<24)|(a<<20)|(b<<16)|imm
        pc+=1
    for warp in range(4):
        rom[64*warp]=0x90000000|pc
        for i in range(warp*16,n,64):
            op(0,3)
            for t,dy in enumerate(FILTERS[k][0]):
                op(6,1,15,imm=(i+dy*16)%n)
                op(6,2,0,imm=n+t)
                op(5,4,1,2);op(0,3,3,4)
            op(7,0,15,3,n+16+i)
        op(10)
    return ''.join(f'@{a:04x} {v:08x}\n' for a,v in sorted(rom.items()))
def generate(k,n,jobs,reuse,b,split,pattern):
    assert n in (128,256) and jobs==2 and 1<=reuse<=40
    span=n+16; pitch=span+n
    assert jobs*pitch+jobs*n<1920
    h=n//16
    p=RV()
    def st(v,reg,off=0):p.code.append(store(v,reg,off))
    def ld(v,reg,off=0):p.code.append(load(v,reg,off))
    def mark(x):p.li(30,x);st(30,31)
    def wait(reg,offset):
        l='w'+str(len(p.code));p.labels[l]=len(p.code)
        ld(9,reg,offset);p.branch(9,10,l+'done');p.branch(0,0,l);p.labels[l+'done']=len(p.code)
    final=span if reuse%2 else 0
    def copy(j,down=False):
        off=final if down else 0
        addr=4*(j*pitch+off)
        for i,v in enumerate((8192+addr if down else addr,addr if down else 8192+addr,n if down else span,1)):
            p.li(25,v);st(25,24,i*4)
        wait(24,12)
    gold=[]
    # A four-bit palette fits the two tiles and both firmware banks in hardware.
    for value in sorted(set(PIX)):p.li(value+1,value)
    for j in range(jobs):
        x=PIX[j*n:(j+1)*n]
        p.li(18,4*j*pitch)
        for i,v in enumerate(x):st(v+1,18,i*4)
        for t in range(16):
            val=FILTERS[k][1][t] if t<3 else 0
            if val:p.code.append(addi(19,0,val))
            st(19 if val else 0,18,4*(n+t))
        # Out-of-band copy for scalar integrity checks; untouched by DMA.
        p.li(20,4*(jobs*pitch+j*n))
        def save():
            ld(21,18);st(21,20);p.inc(18,4);p.inc(20,4)
        p.loop(n,22,save)
        seen=set()
        for i in range(reuse):
            x=reference(k,x);assert tuple(x) not in seen
            seen.add(tuple(x));gold+=x
    bands=pattern=='bands'
    if bands:
        groups=[(a,min(b,h-a)) for a in range(0,h,b)]
    else:
        assert pattern.startswith('rng') or pattern in ('step','late')
        groups=[(0,b),(0,min(3*b+2,h))]
        rng=random.Random(int(pattern[3:]) if pattern.startswith('rng') else 0)
        flags=[rng.randrange(2) if pattern.startswith('rng') else int(i>=(8 if pattern=='step' else 16)) for i in range(40)]
        p.li(26,1936*4);p.li(5,12)
        for i,flag in enumerate(flags):st(5 if flag else 0,26,4*i)
    for j in range(jobs):
        # Each descriptor specifies a row count, immutable source and expected sum.
        p.li(19,4*(1800+32*j))
        for i,(a,count) in enumerate(groups):
            expected=sum(PIX[j*n+a*16:j*n+(a+count)*16])
            for z,val in enumerate((count,4*(jobs*pitch+j*n+a*16),expected)):
                p.li(20,val);st(20,19,12*i+4*z)
    p.li(8,0x4000);p.li(10,2);p.li(24,0x4010);p.li(31,MARK)
    p.li(12,((span//16)<<12)|((n//16)<<20))
    def finish():
        if not bands:
            ld(28,26);p.inc(26,4);p.alu(16,15,28)
        ld(23,16);ld(19,16,4);ld(22,16,8)
        if bands:
            p.inc(16,12)
            tag='band'+str(len(p.code))
            p.branch(16,17,tag);p.branch(0,0,tag+'end')
            p.labels[tag]=len(p.code);p.alu(16,15,0);p.labels[tag+'end']=len(p.code)
        p.li(21,0)
        loop='row'+str(len(p.code));p.labels[loop]=len(p.code)
        for i in range(16):
            ld(20,19,4*i);p.alu(21,21,20)
        p.inc(19,64);p.inc(23,-1);p.branch(23,0,loop+'end');p.branch(0,0,loop)
        p.labels[loop+'end']=len(p.code)
        p.branch(21,22,loop+'ok');mark(4);p.labels[loop+'ok']=len(p.code)
        wait(8,4)
    mark(1)
    for j in range(jobs):
        p.li(15,4*(1800+32*j))
        if bands:p.alu(16,15,0);p.code.append(addi(17,15,12*len(groups)))
        else:p.li(26,1936*4)
        if split and j==0:copy(j)
        p.li(11,1+pitch*j);p.alu(13,11,11);p.alu(13,13,12)
        st(11,8)
        if split:copy(0,True) if j else copy(1)
        finish()
        def resident():
            p.code.append((1<<30)|(11<<20)|(13<<15)|(11<<7)|0x33)
            st(11,8);finish()
        if reuse>1:p.loop(reuse-1,27,resident)
        if split and j:copy(1,True)
    mark(2)
    for j in range(jobs):
        p.li(1,4*(j*pitch+final))
        def read():ld(6,1);p.inc(1,4)
        p.loop(n,4,read)
    mark(3)
    p.labels['stop']=len(p.code);p.branch(0,0,'stop')
    if len(p.code)>1024:raise ValueError(('ROM length',len(p.code)))
    return p.finish(),device(k,n),gold,pitch,span
