"""Prepare two resident firmware banks per design, plus independent AXI expectations."""
from pathlib import Path
import sys,json,csv,shutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workload import ROOT,program
from run import OUT
# kernel,n,jobs,b,pattern,shared policy,gap,pace,bank A,bank B
CASES={
'mix_cal': ('mix',128,4,5,'hot',2,2,0,2,3),
'mix_switch': ('mix',128,4,5,'hot',2,2,0,11,12),
'mix_global': ('mix',128,4,5,'hot',0,2,0,11,12),
'mat_switch': ('mat',256,2,48,'stride',0,0,0,19,20),
'fir_cal': ('fir',128,4,4,'alternate',2,2,0,3,4),
'fir_long': ('fir',128,4,4,'alternate',2,2,0,13,22),
'mat_slow': ('mat',256,2,48,'stride',2,2,5,22,23),
'mat_triple': ('mat',256,2,16,'triple',2,1,0,8,31),
'mat_phase_a': ('mat',256,2,16,'triple',2,1,0,3,4),
'mat_phase_b': ('mat',256,2,16,'triple',2,1,0,5,6),
'mat_phase_c': ('mat',256,2,16,'triple',2,1,0,7,8)}
FIELDS='cycles gpu dma simultaneous words checked total period cpu_wait gpu_wait joint'.split()
def hexfile(path,v):
    path.write_text(''.join(f'{x:08x}\n' for x in v))
def pack(name,folder,interval=True):
    k,n,j,b,p,bank,g,d,lo,hi=CASES[name]
    assert n*j==512
    ident=0xCA100000+list(CASES).index(name)
    folder.mkdir(parents=True,exist_ok=True)
    cfg=dict(name=name,id=ident,shared_bank_mode=bank,gap=g,pace=d,records={})
    if not interval: cfg["interval"]=False
    rows=[]
    for path in ('dependent','alternate','additional','triple'):
        with (OUT/(path+'.csv')).open() as f:rows.extend(csv.DictReader(f))
    for split in (0,1):
        cpu=[]
        for cmd,r in ((26,lo),(27,hi)):
            m=2 if split else int(bank==2)
            x,=[a for a in rows if (a['kernel'],a['pattern'])==(k,p) and
                [int(a[z]) for z in ('n','jobs','blocks','mode','gap','pace','reuse')]==[n,j,b,m,g,d if split else 0,r]]
            image,gpu,gold,_,_=program(k,n,j,r,b,split,p)
            final=[v for h in range(j) for v in gold[((h+1)*r-1)*n:(h+1)*r*n]]
            words=[int(v,16) for v in image.split()[1:]]
            cpu+=words+[0]*(1024-len(words))
            stats=[int(x[z]) for z in FIELDS]+[j*r,ident]
            if not interval: stats[7]=0
            cfg['records'][f'{split}-{cmd}']=dict(reuse=r,stats=stats,expected=final)
            hexfile(folder/f'stats{split}_{cmd}.hex',stats)
            hexfile(folder/f'gold{cmd}.hex',final)
            (folder/'gpu.hex').write_text(gpu)
        hexfile(folder/('dma_cpu.hex' if split else 'cpu.hex'),cpu)
    (folder/'expected.json').write_text(json.dumps(cfg,indent=1))
    vals=dict(BANK=bank,GAP=g,PACE=d,LOW=lo,HIGH=hi,ID=ident)
    defs=''.join(f'`define CAL_{key} {value}\n' for key,value in vals.items())
    if not interval: defs+='`define CAL_NO_INTERVAL\n'
    src=folder/'src'
    src.mkdir(exist_ok=True)
    shutil.copytree(ROOT/'rtl',src/'rtl',dirs_exist_ok=True)
    original=ROOT/'fpga/pynq'
    (src/'uma_axi.sv').write_text(defs+(original/'uma_axi.sv').read_text())
    tcl=(original/'kd240.tcl').read_text().replace('set defines {UMA_AXI_MONITOR}', 'set defines {UMA_AXI_MONITOR CAL_MONITOR}')
    # Preserve the thread settings of the matched pair and its calibration.
    # Use a single Vivado process with more worker threads for the rest.
    if name not in ('mix_switch','mix_cal'):
        tcl=tcl.replace('set_param general.maxThreads 1','set_param general.maxThreads 2')
        tcl=tcl.replace('set_param general.maxThreads 4','set_param general.maxThreads 8')
    (src/'kd240.tcl').write_text(tcl)
    tb=(original/'axi_tb.sv').read_text().split('    reg [31:0] gold')[0]
    tb=tb.replace('uma_axi #(.SPLIT(SPLIT))','uma_axi #(.CPU_IMAGE(SPLIT ? "dma_cpu.hex" : "cpu.hex"),.SPLIT(SPLIT))')
    (src/'axi_tb.sv').write_text(tb+(Path(__file__).parent/'checks.svh').read_text())
    shutil.copyfile(Path(__file__).parent/'verify.py',folder/'verify.py')
if __name__=='__main__':
    pack(sys.argv[1],Path(sys.argv[2]),'--no-interval' not in sys.argv)
