"""Export FIR-128 demo ROMs and smoke-test the exported files."""
from measure import BUILD, MODES, gpu, program
import subprocess

for reuse,blocks in ((1,0),(26,6),(27,6)):
    for mode in MODES:
        directory = BUILD/'demo'/f'{mode}-{reuse}'
        directory.mkdir(parents=True,exist_ok=True)
        image,gold,pitch,inputs,outputs = program('fir',128,4,reuse,blocks,mode)
        (directory/'cpu.hex').write_text(image)
        (directory/'gpu.hex').write_text(gpu('fir',128))
        (directory/'gold.hex').write_text(''.join(f'{x:08x}\n' for x in gold))
        command = [BUILD/f'm{int(mode!="uma")}/Vstream_tb','+J=4',
                   f'+P={pitch}',f'+I={inputs}',f'+O={outputs}',f'+R={reuse}']
        run = subprocess.run(command,cwd=directory,capture_output=True,text=True,check=True)
        print(directory.name,next(l for l in run.stdout.splitlines() if l.startswith('RESULT ')))
