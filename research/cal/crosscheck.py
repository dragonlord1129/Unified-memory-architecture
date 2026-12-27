"""Replay the actual stimuli on Icarus Verilog and compare all reported counters."""
from run import *
from analyze import load
import tempfile
from pathlib import Path
def replay():
    data=load()
    use=[('mix',128,4,12,5,'hot',m,2,0) for m in range(3)]
    use+=[('stencil',80,6,4,4,'hot',2,1,5),('mat',256,2,4,48,'stride',1,0,0)]
    for key in use:
        k,n,j,r,b,p,m,g,d=key
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            image,gpu,gold,pitch,span=program(k,n,j,r,b,m==2,p)
            (tmp/'gpu.hex').write_text(gpu);(tmp/'cpu.hex').write_text(image)
            (tmp/'gold.hex').write_text(''.join(f'{x:08x}\n' for x in gold))
            rtl=sorted(str(x) for x in (ROOT/'rtl').rglob('*') if x.suffix in ('.v','.sv'))
            subprocess.run(['iverilog','-g2012','-s','cal_tb',f'-Pcal_tb.MODE={m}',f'-Pcal_tb.GAP={g}',f'-Pcal_tb.PACE={d}','-o','sim',*rtl,ROOT/'research/cal/cal_tb.sv'],cwd=tmp,check=True)
            out=subprocess.check_output(['vvp','sim',f'+J={j}',f'+P={pitch}',f'+I={span}',f'+O={n}',f'+R={r}',f'+S={span}','+H=0'],cwd=tmp,text=True,timeout=180)
            vals=[int(v) for tag in ('RESULT','COUNTERS','PERIOD') for line in out.splitlines() if line.startswith(tag+' ') for v in line.split()[1:]]
            assert vals==[data[key][z] for z in FIELDS],(key,vals,data[key])
            print('Icarus PASS',*key,*vals,flush=True)
if __name__=='__main__':replay()
