"""KD240 FIR-128 comparison. Run all three overlays in a single PYNQ kernel."""
from pathlib import Path
from time import time_ns
import hashlib
import json
import os
from benchmark import run_fir


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(repeats=3):
    import pynq
    from pynq import Clocks, MMIO, Overlay

    root = Path(__file__).resolve().parent
    model = Path('/proc/device-tree/model').read_bytes().rstrip(b'\0').decode()
    require('KD240' in model, model)
    manifest = json.loads((root / 'manifest.json').read_text())
    for name, expected in manifest['files'].items():
        require(digest(root / name) == expected, f'Checksum failed for {name}')
    gold = [int(x, 16) for x in (root / 'gold.hex').read_text().split()]
    require(len(gold) == 512, 'Expected 512 reference words')
    result = dict(board=model, pynq=pynq.__version__, pid=os.getpid(),
                  manifest_sha256=digest(root/'manifest.json'), designs={})
    output = root / f'capture-{time_ns()}.json'
    print(model, 'PYNQ', pynq.__version__, 'kernel PID', os.getpid())
    print('Capture', output.name, flush=True)
    # Restore Global UMA last so the earlier notebook still addresses its design.
    for mode in ['serial', 'overlap', 'uma']:
        ol = Overlay(str(root / (mode + '.bit')), download=False)
        ip = ol.ip_dict['uma_0']
        require((ip['phys_addr'], ip['addr_range']) == (0xA0000000, 4096), 'Unexpected address')
        # This Ubuntu KD240 uses a 1.5 GHz PLL instead of the 1 GHz assumed by Vivado.
        # Override the in-memory divider before download, leaving the HWH intact.
        ol.clock_dict[0].update(enable=1, divisor0=15, divisor1=1)
        ol.download()
        mhz = Clocks.fclk0_mhz
        require(ol.is_loaded() and abs(mhz-100) < 0.01, f'{mode} clock/load error: {mhz}')
        mm = MMIO(ip['phys_addr'], ip['addr_range'])
        ident, split = mm.read(0x24), mm.read(0x28)
        require(ident == 0x554D4101 and split == int(mode != 'uma'), 'Wrong peripheral')
        entry = result['designs'][mode] = dict(
            pid=os.getpid(), frequency_mhz=mhz, split=split, peripheral_id=hex(ident),
            bit_sha256=digest(root / (mode+'.bit')), runs=[])
        for i in range(repeats):
            stats, samples = run_fir(mm)
            status = mm.read(4)
            clock = Clocks.fclk0_mhz
            mismatches = [j for j,x in enumerate(samples) if x != gold[j]]
            entry['runs'].append(dict(stats=stats, status=status, frequency_mhz=clock,
                                      samples=samples, mismatches=mismatches))
            output.write_text(json.dumps(result, indent=2)+'\n')
            print(f"{mode:8} {i+1}  {clock:.3f} MHz  {stats['cycles']:,} cycles  "
                  f"{stats['cycles']/clock:.2f} µs  {len(samples)-len(mismatches)}/512", flush=True)
            require(status == 2 and clock == mhz and not mismatches, f'{mode} readback failed')
            require(stats == manifest['expected'][mode], f'{mode} counters differ: {stats}')
        del mm, ol
    return result


def summary(result):
    from IPython.display import HTML, display
    rows = []
    for label, mode in [('Global UMA','uma'),('Serial DMA','serial'),('Overlapping DMA','overlap')]:
        d = result['designs'][mode]
        s = d['runs'][0]['stats']
        cells = [label, f"{s['cycles']:,}", f"{s['cycles']/d['frequency_mhz']:.2f}",
                 s['gpu_cycles'], s['dma_cycles'], s['overlap_cycles'], s['dma_words'],
                 s['total'], f"{len(d['runs'])} × 512"]
        rows.append('<tr>'+''.join(f'<td>{x}</td>' for x in cells)+'</tr>')
    headers = ['Design','Cycles','µs','GPU busy','DMA busy','Both busy','Words copied','Total cycles','Verified']
    display(HTML('<table><thead><tr>'+''.join(f'<th>{x}</th>' for x in headers)+
                 '</tr></thead><tbody>'+''.join(rows)+'</tbody></table>'))
