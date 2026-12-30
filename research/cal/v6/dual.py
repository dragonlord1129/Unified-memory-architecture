"""Independent port cooldowns and separate read paths. Serialize same-word conflicts."""
import sys,subprocess,tempfile,os
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'v5'))
from odd import *
extra=int('--extra' in sys.argv)
suffix='slow' if extra else 'dual'
out=ROOT/'results/cal/v6'
if extra:out=out/'slow'
out.mkdir(exist_ok=True,parents=True)
build=ROOT/'build/v6'/suffix
build.mkdir(exist_ok=True,parents=True)
s=(ROOT/'rtl/shared_sram.sv').read_text()
s=s[:s.index('    wire available')]+'''
    reg [CW-1:0] cpu_cd;
    wire ca=!reset && !cpu_rsp && cpu_cd==0;
    wire ga=!reset && !gpu_rsp && cooldown==0;
    wire conflict=(cpu_addr[17:6]==gpu_addr[15:4]) && gpu_mask[cpu_addr[5:2]];
    assign cpu_ready=ca && !(conflict && ga && gpu_valid && prefer_gpu);
    assign gpu_ready=ga && !(conflict && ca && cpu_valid && !prefer_gpu);
    wire cpu_fire=cpu_valid && cpu_ready;
    wire gpu_fire=gpu_valid && gpu_ready;
    always @(posedge clk) begin
        if(reset) begin cpu_cd<=0; cooldown<=0; end
        else begin
            if(cpu_fire) cpu_cd<=CW'(PORT_GAP+1);
            else if(cpu_cd!=0) cpu_cd<=cpu_cd-1'b1;
            if(gpu_fire) cooldown<=CW'(PORT_GAP+1);
            else if(cooldown!=0) cooldown<=cooldown-1'b1;
        end
    end
    wire [31:0] scalar_data[0:15];
'''+s[s.index('    wire cpu_legal'):]
s=s.replace('gpu_rdata[cpu_bank]','scalar_data[cpu_bank]').replace('sixteen single-port','sixteen dual-port')
s=s[:s.index('        wire line_bank')]+'''
        reg [31:0] cpu_q;
        assign scalar_data[i]=cpu_q;
        assign gpu_rdata[i]=read_data;
        always @(posedge clk) begin
            if(scalar && cpu_legal) begin
                if(cpu_write) words[cpu_addr[6 +: ROW_BITS]]<=cpu_wdata;
                else cpu_q<=words[cpu_addr[6 +: ROW_BITS]];
            end
            if(gpu_fire && gpu_legal && gpu_mask[i]) begin
                if(gpu_write) words[gpu_addr[4 +: ROW_BITS]]<=gpu_wdata[i];
                else read_data<=words[gpu_addr[4 +: ROW_BITS]];
            end
            if(scalar && gpu_fire && gpu_mask[i] && conflict) $fatal(1,"port collision");
        end
    end
endmodule
'''
(build/'shared_sram.sv').write_text(s)
run.BUILD=build
for g in (0,1,2,4):
    d=build/f'1-{g}-0'
    with tempfile.TemporaryDirectory() as t:
        rtl=ROOT/'rtl'
        sources=[x for pat in ('*.sv','cpu/*.v','gpu/*.v','gpu/*.sv') for x in rtl.glob(pat) if x.name!='shared_sram.sv']
        subprocess.run(['verilator','--binary','--timing','-j','2','-Wno-fatal','--top-module','cal_tb','-GMODE=1',f'-GGAP={g+extra}','-GPACE=0','--Mdir',t,*sources,build/'shared_sram.sv',here.parent/'cal_tb.sv'],check=True)
        d.mkdir(exist_ok=True)
        import shutil
        shutil.copy(Path(t)/'Vcal_tb',d)
os.environ['CAL_WORKERS']='3'
for label,rs in [('calibration',(1,2,3)),('targets',TARGETS)]:
    run.sweep([x for x in cases(rs) if x[6]==1],out/(label+'.csv'))
