"""Hardware capture for FIR reuse experiments. Predictions are kept out of measurement."""
import hashlib
import json
import os
from pathlib import Path
from time import time_ns
from benchmark import run_fir

ROOT = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(name):
    return hashlib.sha256((ROOT/name).read_bytes()).hexdigest()


def prepare():
    import pynq
    board = Path('/proc/device-tree/model').read_bytes().rstrip(b'\0').decode()
    require('KD240' in board, 'Expected the KD240')
    spec = json.loads((ROOT/'cross_manifest.json').read_text())
    for name, expected in spec['files'].items():
        require(sha(name) == expected, f'File changed: {name}')
    result = dict(board=board, pynq=pynq.__version__, pid=os.getpid(),
                  capture=f'crossover-{time_ns()}.json',
                  manifest_sha256=sha('cross_manifest.json'), cases={})
    print(board, '• PYNQ', pynq.__version__, '• kernel PID', result['pid'])
    print('Raw capture', result['capture'])
    return result


def load_design(name, split):
    from pynq import Overlay, Clocks, MMIO
    ol = Overlay(str(ROOT/(name+'.bit')), download=False)
    ip = ol.ip_dict['uma_0']
    require((ip['phys_addr'], ip['addr_range']) == (0xa0000000,4096), 'Address mismatch')
    # KD240 Ubuntu uses a 1.5 GHz PL source. Apply its divider before reconfiguration.
    ol.clock_dict[0].update(enable=1, divisor0=15, divisor1=1)
    ol.download()
    require(ol.is_loaded() and abs(Clocks.fclk0_mhz-100)<0.01, 'Clock or load failed')
    mm = MMIO(ip['phys_addr'], ip['addr_range'])
    require(mm.read(0x24)==0x554d4101 and mm.read(0x28)==int(split), 'Unexpected hardware')
    return ol, mm


def measure_pair(result, reuse, repeats=3):
    from pynq import Clocks
    require(reuse in (26,27) and repeats > 0, 'Unsupported configuration')
    require(os.getpid()==result['pid'], 'Kernel changed. Run the setup cell again.')
    gold = [int(v,16) for v in (ROOT/'gold.hex').read_text().split()]
    require(len(gold)==512, 'Wrong reference length')
    for mode in ('uma','overlap'):
        name = f'{mode}_{reuse}'
        ol, mm = load_design(name, mode=='overlap')
        case = dict(pid=os.getpid(), bit_sha256=sha(name+'.bit'), cpu_sha256=sha(name+'_cpu.hex'),
                    frequency_mhz=Clocks.fclk0_mhz, runs=[])
        result['cases'][name] = case
        for rep in range(repeats):
            stats, samples = run_fir(mm)
            status = mm.read(4)
            mhz = Clocks.fclk0_mhz
            errors = [i for i,(s,g) in enumerate(zip(samples,gold)) if s!=g]
            case['runs'].append(dict(stats=stats, status=status, samples=samples,
                                     mismatches=errors, frequency_mhz=mhz))
            path = ROOT/result['capture']
            pending = path.with_suffix('.tmp')
            pending.write_text(json.dumps(result,indent=2)+'\n')
            pending.replace(path)
            require(status==2 and mhz==case['frequency_mhz'] and not errors, f'{name} failed')
            print(f"{name:12}  run {rep+1}    {stats['cycles']:,} cycles    "
                  f"{stats['cycles']/mhz:.3f} µs    512/512    {mhz:.3f} MHz")
        del mm, ol


def restore():
    load_design('uma',False)
    print('Single-launch Global UMA is loaded and idle.')


def compare_counts(result, predicted):
    from IPython.display import HTML, display
    spec = json.loads((ROOT/'cross_manifest.json').read_text())
    rows = []
    observed = {}
    for n in (26,27):
        for mode,label in [('uma','Global UMA'),('overlap','Overlapping DMA')]:
            name = f'{mode}_{n}'
            case = result['cases'][name]
            counts = [r['stats']['cycles'] for r in case['runs']]
            require(len(counts)==3 and len(set(counts))==1, f'Inconsistent runs: {counts}')
            measured = observed[n,mode] = counts[0]
            model = predicted[n,mode]
            rtl = spec['rtl'][name]
            agree = all(r['stats']==rtl for r in case['runs'])
            cells = [n,label,f'{model:,}',f"{rtl['cycles']:,}",f'{measured:,}',measured-model,
                     f"{measured/case['frequency_mhz']:.3f}",'Match' if agree else 'Mismatch']
            rows.append('<tr>'+''.join(f'<td>{v}</td>' for v in cells)+'</tr>')
    headings = ['Launches/job','Architecture','Model','RTL','KD240','KD240 − model','µs','All RTL counters']
    display(HTML('<table><thead><tr>'+''.join(f'<th>{h}</th>' for h in headings)+
                 '</tr></thead><tbody>'+''.join(rows)+'</tbody></table>'))
    return observed
