"""Inject controlled extra grant delays on shared and split SRAM ports.
Responses retain one-cycle latency. Each physical port has private state.
"""
from pathlib import Path
import os,sys,tempfile,subprocess,shutil,csv
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
import run
from workload import ROOT
out=ROOT/'results/cal/v8'
masks={'periodic':'phase==4','burst':'phase>=12','seeded':'lfsr[1:0]==0'}
def build(name):
    run.BUILD=ROOT/'build/v8'/name
    run.BUILD.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        shutil.copytree(ROOT/'rtl',base/'rtl')
        if name=='serial':
            soc=base/'rtl/uma_soc.sv'
            assert soc.read_text().count('pipeline_top #')==1
            soc.write_text(soc.read_text().replace('pipeline_top #','serial_cpu #'))
            shutil.copy(here/'serial_cpu.sv',base/'rtl')
        for module,fire in [('shared','cpu_fire || gpu_fire'),('scalar','valid && ready')]:
            if name=='serial':break
            path=base/f'rtl/{module}_sram.sv'
            s=path.read_text()
            assert s.count("CW'(PORT_GAP+1)")==1
            code=f"""reg [3:0] phase;
    reg [15:0] lfsr;
    wire delay_grant = {masks[name]};
    always @(posedge clk) begin
        if(reset) begin phase <= 0; lfsr <= 16'hb41d; end
        else if ({fire}) begin
            phase <= phase=={4 if name=='periodic' else 15} ? 0 : phase+1'b1;
            lfsr <= {{lfsr[14:0],lfsr[15]^lfsr[13]^lfsr[12]^lfsr[10]}};
        end
    end
    """
            s=s.replace('localparam CW = $clog2(PORT_GAP+2);',code+'localparam CW = $clog2(PORT_GAP+3);')
            assert 'wire delay_grant' in s
            path.write_text(s.replace("CW'(PORT_GAP+1)","CW'(PORT_GAP+1)+CW'(delay_grant)"))
        shutil.copy(here.parent/'cal_tb.sv',base)
        for m in [1,2]:
            d=run.BUILD/f'{m}-2-0'
            d.mkdir(exist_ok=True)
            with (d/'build.log').open('w') as log:
                subprocess.run(['bash','-c',f'verilator --binary --timing -j 2 -Wno-fatal --top-module cal_tb -GMODE={m} -GGAP=2 -GPACE=0 --Mdir obj{m} rtl/*.sv rtl/{{cpu,gpu}}/*.v rtl/gpu/*.sv cal_tb.sv'],cwd=base,stdout=log,stderr=subprocess.STDOUT,check=True)
            shutil.copy(base/f'obj{m}/Vcal_tb',d)
def load(path):
    with path.open() as f:
        return {tuple(x[k] if k in ['kernel','pattern'] else int(x[k]) for k in run.KEY):int(x['cycles']) for x in csv.DictReader(f) if x['mode']!='0' and x['gap']=='2' and x['pace']=='0'}
data=load(run.OUT/'alternate.csv')|load(run.OUT/'triple.csv')
assert len(data)==336
for name in ['baseline',*masks,'serial']:
    if name=='baseline':a=data
    else:
        path=out/(name+'.csv')
        if '--run' in sys.argv or ('--serial' in sys.argv and name=='serial'):
            build(name)
            run.sweep(data,path)
        a=load(path)
        assert a.keys()==data.keys()
    for method in ['one interval totals','matched']:
        losses=[];errors=[];pcts=[]
        for k,n,j,r,b,s,m,g,d in a:
            L=2 if s=='alternate' else 6
            if m!=2 or r<=L+2:continue
            def t(q):return [a[k,n,j,q,b,s,x,g,d] for x in (1,2)]
            if method!='matched': L=1
            q=3+(r-3)%L
            y=[x+(r-q)//L*(z-u) for x,z,u in zip(t(q),t(2+L),t(2))]
            v=t(r)
            loss=v[y.index(min(y))]-min(v)
            losses.append(loss);pcts.append(100*loss/min(v))
            errors.append(max(abs(c-h) for c,h in zip(y,v)))
        print(name,method,len(losses),sum(x>0 for x in losses),max(errors),max(pcts),flush=True)
