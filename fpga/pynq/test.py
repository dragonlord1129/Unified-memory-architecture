"""Run the AXI wrapper against existing FIR demo ROMs and archived counters."""
import csv
import sys
from dual_rom import pack
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / 'fpga/pynq'
sources = sorted(p for p in (ROOT / 'rtl').rglob('*') if p.suffix in ('.sv', '.v'))
fields = 'cycles gpu dma simultaneous words checked total'.split()


def run(dual=False, optical=False):
    dual = dual or optical
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        # Keep spaces out of paths used by Verilator's generated makefiles.
        (work/'src').symlink_to(ROOT, target_is_directory=True)
        for split in (0, 1):
            defines = ['-DUMA_AXI_MONITOR']
            if optical:
                defines.append('-DFIR_INPUT')
            if dual:
                defines.append('-DFIR_DUAL')
            if split or dual:
                defines.append('-DK24_DMA_REQUEST_DATA')
            subprocess.run(['verilator', '--binary', '--timing', '--timescale', '1ns/1ps', '-j', '2',
                            '--top-module', 'axi_tb', '--Mdir', f'obj{split}',
                            *defines, f"-GSPLIT=1'b{split}",
                            *[Path('src')/p.relative_to(ROOT) for p in sources],
                            'src/fpga/pynq/uma_axi.sv', 'src/fpga/pynq/axi_tb.sv'],
                           cwd=work, check=True, stdout=subprocess.DEVNULL)
        if dual:
            pack(work, optical)
            if optical:
                from random import Random
                rng = Random(512)
                x = [rng.randrange(-75,76) for _ in range(540)]
                y = [sum(x[j+i+t]*x[j+131+t] for t in range(4)) for j in range(0,540,135) for i in range(128)]
                for name,v in [('vector',x),('gold',y)]:
                    (work/f'{name}.hex').write_text(''.join(f'{a&65535:08x}\n' for a in v))
                for split in (0,1):
                    if split:
                        (work/'cpu.hex').write_bytes((work/'dma_cpu.hex').read_bytes())
                    subprocess.run([work/f'obj{split}'/'Vaxi_tb'],cwd=work,check=True,timeout=90)
                return
            with (ROOT/'results/stream/boundary.csv').open() as f:
                rows = {(r['mode'],r['reuse']):r for r in csv.DictReader(f)
                        if (r['kernel'],r['size'],r['jobs'],r['blocks'])==('fir','128','4','6')}
            for split,mode in enumerate(('uma','overlap')):
                if split:
                    (work/'cpu.hex').write_bytes((work/'dma_cpu.hex').read_bytes())
                for n in ('26','27'):
                    row = rows[mode,n]
                    (work/f'stats{n}.hex').write_text(''.join(f'{int(row[k]):08x}\n' for k in fields))
                subprocess.run([work/f'obj{split}'/'Vaxi_tb'],cwd=work,check=True,timeout=90)
            return
        cases = 0
        for name in ('runs', 'boundary'):
            with (ROOT / f'results/stream/{name}.csv').open() as f:
                for row in csv.DictReader(f):
                    if (row['kernel'], row['size'], row['jobs']) != ('fir', '128', '4'):
                        continue
                    if (row['reuse'], row['blocks']) not in [('1','0'), ('26','6'), ('27','6')]:
                        continue
                    case = row['mode'] + '-' + row['reuse']
                    rom = ROOT / 'build/stream/demo' / case
                    for file in ('cpu.hex','gpu.hex','gold.hex'):
                        (work/file).write_bytes((rom/file).read_bytes())
                    (work/'stats.hex').write_text(''.join(f'{int(row[k]):08x}\n' for k in fields))
                    print(case, flush=True)
                    subprocess.run([work / f"obj{int(row['mode'] != 'uma')}" / 'Vaxi_tb'],
                                   cwd=work, check=True, timeout=90)
                    cases += 1
        assert cases == 7, cases


if __name__ == '__main__':
    run("--dual" in sys.argv, "--optical" in sys.argv)
