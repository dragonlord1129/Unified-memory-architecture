"""Pack the verified demo programs into two 1024-word banks per RISC-V core."""
from pathlib import Path
import sys

def pack(out, optical=False):
    demo = Path(__file__).resolve().parents[2]/'build/stream/demo'
    for mode, filename in [('uma','cpu.hex'), ('overlap','dma_cpu.hex')]:
        banks = []
        for n in (26,27):
            source = demo/f'{mode}-{n}'
            if optical:
                kind = 'serial' if mode=='overlap' and n==26 else mode
                source = demo/f'{kind}-1'
            for name in ('gpu.hex','gold.hex'):
                data = (source/name).read_bytes()
                if data != (demo/'uma-26'/name).read_bytes():
                    raise ValueError(f'Inconsistent {source/name}')
                (out/name).write_bytes(data)
            words = (source/'cpu.hex').read_text().split()
            if words[0]!='@0' or not 1 < len(words) <= 1025 or any(len(w)!=8 for w in words[1:]):
                raise ValueError(f'Invalid firmware {source}')
            banks.append(words[1:] + ['00000000']*(1025-len(words)))
        changes = [(a,b) for a,b in zip(*banks) if a!=b]
        if not optical and changes != [('01900d93','01a00d93')]*4:
            raise ValueError(f'Unexpected loop changes in {mode}')
        (out/filename).write_text('\n'.join(banks[0]+banks[1])+'\n')

if __name__=='__main__':
    pack(Path(sys.argv[1]), '--optical' in sys.argv)
