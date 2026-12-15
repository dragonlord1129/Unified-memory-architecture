"""Check every version of the vector at the GPU store and after the host copy."""
import csv
import random
import subprocess
from run import BUILD, HERE, MODES, binary
from firmware import cpu,gpu

def run_case(mode,policy,repeats,seed):
    n=32
    rng=random.Random(seed)
    a=[rng.randint(1,31) for _ in range(n)]
    b=[rng.randint(1,31) for _ in range(n)]
    all_gold=[]
    for launch in range(repeats):
        if launch and policy in ('fresh','partial'):
            b=[repeats-launch]*n
            if policy=='fresh':a=b[:]
        all_gold.extend(x+y for x,y in zip(a,b))
    folder=BUILD/f'resident-{mode}-{policy}-{repeats}-{seed}'
    folder.mkdir(exist_ok=True)
    (folder/'cpu.hex').write_text(cpu('add',n,mode,policy='status',reuse=repeats,residency=policy,seed=seed))
    (folder/'gpu.hex').write_text(gpu('add',n))
    (folder/'gold.hex').write_text(''.join(f'{x:08x}\n' for x in all_gold[-n:]))
    (folder/'versions.hex').write_text(''.join(f'{x:08x}\n' for x in all_gold))
    with (folder/'run.log').open('w') as f:
        subprocess.run([binary(mode),'+FIRST=64','+WORDS=32',f'+VERSIONS={repeats}',
                        f'+VISIBLE={int(policy!="final")}'],cwd=folder,stdout=f,stderr=subprocess.STDOUT,timeout=20,check=True)
    log=(folder/'run.log').read_text().splitlines()
    ben=next(row.split()[1:] for row in log if row.startswith('BENCH '))
    study=next(row.split()[1:] for row in log if row.startswith('STUDY '))
    inbound=64+(repeats-1)*{'partial':32,'fresh':64}.get(policy,0)
    outbound=32*(1 if policy=='final' else repeats)
    words=int(ben[-1])+int(study[-1])
    assert int(study[6])==repeats and words==((inbound+outbound) if mode in ('dma','split') else 0)
    return [mode,policy,repeats,seed,ben[0],ben[4],inbound if words else 0,outbound if words else 0]

if __name__=='__main__':
    BUILD.mkdir(parents=True,exist_ok=True)
    rows=[run_case(m,p,r,s) for m in MODES if m!='scalar'
          for p in ('final','visible','partial','fresh') for r in (1,2,4,8,16,32) for s in (17,1729,8041)]
    with (HERE/'results/residency.csv').open('w') as f:
        w=csv.writer(f);w.writerow('mode scenario launches seed cycles busy input_words output_words'.split());w.writerows(rows)
    print(f'{len(rows)} version-checked runs')
