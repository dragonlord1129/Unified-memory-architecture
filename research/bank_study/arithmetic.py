"""Check architectural integer widths separately from the matched workload timings."""
import csv
from operator import add, mul
import subprocess
from run import BUILD, HERE, MODES, binary
from firmware import cpu, gpu

a = [0,1,0x7fff,0x8000,0xffff,0x10000,0x10001,0xffff_fffe]*2
b = [0,2,1,0x8000,2,0xffff,0,3,1,0xffff,0x7fff,0,1,2,3,0x8000]
rows = []
for mode in MODES:
    bits = 32 if mode=='scalar' else 16
    for kernel,operation in [('add',add),('dot',mul)]:
        folder=BUILD/f'width-{mode}-{kernel}'
        folder.mkdir(parents=True,exist_ok=True)
        (folder/'cpu.hex').write_text(cpu(kernel,16,mode,policy='status',vectors=(a,b)))
        (folder/'gpu.hex').write_text(gpu(kernel,16))
        expected=[operation(x,y) % (1<<bits) for x,y in zip(a,b)]
        (folder/'gold.hex').write_text(''.join(f'{v:08x}\n' for v in expected))
        proc=subprocess.run([binary(mode),'+FIRST=32','+WORDS=16'],cwd=folder,capture_output=True,text=True,timeout=30)
        (folder/'run.log').write_text(proc.stdout+proc.stderr)
        proc.check_returncode()
        assert any(line.startswith('BENCH ') and line.split()[2]=='16' for line in proc.stdout.splitlines())
        for i,(x,y,v) in enumerate(zip(a,b,expected)):
            rows.append([mode,kernel,bits,i,x,y,v])
with (HERE/'results/arithmetic.csv').open('w') as f:
    w=csv.writer(f);w.writerow('mode kernel result_bits lane input_a input_b verified_word'.split());w.writerows(rows)
print(f'PASS {len(rows)} overflow, truncation and boundary result words')
