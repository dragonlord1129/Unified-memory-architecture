"""Prepare dual-system images with policy latched at the AXI batch boundary.
Shared command bit 6 selects CPU-first, bit 7 selects global. Split ignores policy.
The original design sources remain unchanged. Fail closed on source drift.
"""
import sys,shutil,json,subprocess,csv
from pathlib import Path
HERE=Path(__file__).resolve().parent
CAL=HERE.parent
ROOT=CAL.parents[1]
sys.path[:0]=[str(CAL/'kd240'),str(CAL)]
from pack import hexfile,FIELDS
from workload import program
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b)
def prepare(name,d):
    d.mkdir(exist_ok=True,parents=True)
    sys.path.insert(0,str(CAL/'v5'))
    import control
    from odd import firmware
    idx=['cal12','cross3_67','cross68_69'].index(name)
    ident=0xCA800001+idx
    cases=[('flux',80,4,r,2,'stride') for r in [(1,2),(3,67),(68,69)][idx]]
    g,pace=2,0
    gen=firmware.program
    cfg={'id':ident,'name':name,'cases':cases,'gap':g,'pace':pace,'records':{}}
    gpu_image=None
    for split in (0,1):
        cpu=[]
        for i,(k,n,j,r,b,p) in enumerate(cases):
            assert j*n==320
            image,gpu,gold,_,_=gen(k,n,j,r,b,split,p)
            if gpu_image is None:gpu_image=gpu
            assert gpu==gpu_image
            words=[int(x,16) for x in image.split()[1:]]
            assert len(words)<=1024,(name,len(words))
            cpu+=words+[0]*(1024-len(words))
            out=[v for a in range(j) for v in gold[((a+1)*r-1)*n:(a+1)*r*n]]
            hexfile(d/f'gold{26+i}.hex',out)
        hexfile(d/('dma_cpu.hex' if split else 'cpu.hex'),cpu)
    (d/'gpu.hex').write_text(gpu_image)
    (d/'design.json').write_text(json.dumps(cfg,indent=2))
    src=d/'src';src.mkdir(exist_ok=True)
    shutil.copytree(ROOT/'rtl',src/'rtl',dirs_exist_ok=True)
    base=ROOT/'fpga/pynq'
    axi=(base/'uma_axi.sv').read_text()
    axi=axi.replace('512','320')
    axi=once(axi,'reg reuse27;','reg reuse27;\n    reg [1:0] policy;')
    axi=once(axi,'(command == 26 || command == 27)',"command[5:1] == 5'd13 && (!SPLIT || command[7:6]==0)")
    axi=once(axi,'reuse27 <= 0;', 'reuse27 <= 0; policy <= 0;')
    axi=once(axi,'reuse27 <= command[0];','reuse27 <= command[0]; policy <= command[7:6];')
    axi=once(axi,"{31'b0,reuse27} + 32'd26","{24'b0,policy,5'd13,reuse27}")
    axi=once(axi,' .BASED_LAUNCH(1)) soc (',' .BASED_LAUNCH(1)) soc (\n        .policy(policy),')
    defs=dict(BANK=2,GAP=g,PACE=pace,LOW=cases[0][3],HIGH=cases[1][3],ID=ident)
    (src/'uma_axi.sv').write_text(''.join(chr(96)+f'define CAL_{k} {v}\n' for k,v in defs.items())+axi)
    soc=src/'rtl/uma_soc.sv'
    s=once(soc.read_text(),'input clk, reset,','input clk, reset, input wire [1:0] policy,')
    soc.write_text(once(s,'#(.BANK_MODE(BANK_MODE),.PORT_GAP(PORT_GAP)) memory (','#(.BANK_MODE(BANK_MODE),.PORT_GAP(PORT_GAP)) memory (.policy(policy),'))
    sp=src/'rtl/split_sram.sv'
    sp.write_text(once(sp.read_text(),' accelerator ('," accelerator (.policy(2'b00),"))
    sh=src/'rtl/shared_sram.sv'
    s=once(sh.read_text(),'input clk, reset,','input clk, reset, input wire [1:0] policy,')
    s=once(s,'wire disjoint = BANK_MODE!=0','wire disjoint = !policy[1] && BANK_MODE!=0')
    s=once(s,'prefer_gpu <= cpu_fire;', 'prefer_gpu <= cpu_fire && !policy[0];')
    s=once(s,'(BANK_MODE==0 || demand[i]', '(policy[1] || BANK_MODE==0 || demand[i]')
    sh.write_text(s)
    tcl=once((base/'kd240.tcl').read_text(),'set defines {UMA_AXI_MONITOR}', 'set defines {UMA_AXI_MONITOR CAL_MONITOR}')
    tcl=tcl.replace('set_param general.maxThreads 4','set_param general.maxThreads 6')
    (src/'kd240.tcl').write_text(tcl)
    tb=(base/'axi_tb.sv').read_text().split('    reg [31:0] gold')[0]
    tb=tb.replace('uma_axi #(.SPLIT(SPLIT))','uma_axi #(.CPU_IMAGE(SPLIT ? "dma_cpu.hex" : "cpu.hex"),.SPLIT(SPLIT))')
    tb+=(CAL/'kd240/checks.svh').read_text()
    tb=tb.replace('i<2','i<(SPLIT ? 2 : 8)').replace('26+i','26+(i%2)+64*(i/2)').replace('i+1,0,26','1+(i%2),0,26').replace('27-i','27-(i%2)').replace('gold%0d.hex",26+(i%2)+64*(i/2)','gold%0d.hex",26+(i%2)')
    (src/'axi_tb.sv').write_text(tb.replace('511','319').replace('512','320'))
if __name__=='__main__':prepare(sys.argv[1],Path(sys.argv[2]))
