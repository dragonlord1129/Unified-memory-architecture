"""Compile the CPU-first reference as a static design without runtime control."""
from study import *
import run,subprocess,tempfile
from overlay import once
def main():
    with tempfile.TemporaryDirectory() as name:
        run.BUILD=Path(name)
        run.program=generate
        target=run.BUILD/'shared_sram.sv'
        source=ROOT/'rtl/shared_sram.sv'
        base=source.read_text()
        target.write_text(once(base,'prefer_gpu <= cpu_fire;', 'prefer_gpu <= (WORDS==4096) ? 0 : cpu_fire;'))
        files=[str(target if p==source else p) for expr in ('rtl/*.sv','rtl/cpu/*.v','rtl/gpu/*.v','rtl/gpu/*.sv') for p in sorted(ROOT.glob(expr))]
        for m in (0,1):
            subprocess.run(['verilator','--binary','--timing','-j','1','-Wno-fatal','--top-module','cal_tb',f'-GMODE={m}','-GGAP=2','-GPACE=0','--Mdir',str(run.BUILD/f'{m}-2-0'),*files,str(HERE.parent/'cal_tb.sv')],check=True,cwd=name)
        run.sweep([(*t,m,2,0) for t in board_cases for m in (0,1)],OUT/'priority_app.csv')
if __name__=='__main__':main()
