"""Collect K24 FIR measurements only from complete, matching artifacts."""
import csv
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'research/bank_study'))
from check_timing import slacks
from gate_trace import check_trace

out = ROOT/'results/stream/k24_100'
build = ROOT/'build/stream/k24_100'


def metric(text, label):
    return float(re.search(r'\|\s*'+re.escape(label)+r'\*?\s*\|\s*([\d.]+)',text)[1])


def collect(mode, cycles, static_only=False):
    folder = build/mode
    def read(name):
        return (folder/name).read_text()
    log = read('gui.log')
    assert re.search(r'^STREAM_THREADS [1-8]$',log,re.M) and 'STREAM_ROUTED /' in log
    assert 'xck24-ubva530-2LV-c' in log and 'BASED_LAUNCH=1' in log
    for image in ('cpu.hex','gpu.hex','gold.hex'):
        assert read(image)==(build.parent/'demo'/(mode+'-1')/image).read_text()
    route = read('route.rpt')
    assert re.search(r'routing errors\.+\s*:\s*0\s*:',route)
    wns,whs,wpws = slacks(folder/'timing.rpt')
    assert 'period 10.0' in read('clock.xdc')
    area = read('area.rpt')
    synth = read('synth_area.rpt')
    row = dict(mode=mode,synth_luts=int(metric(synth,'CLB LUTs')),
               synth_ff=int(metric(synth,'CLB Registers')),
               lut=int(metric(area,'CLB LUTs')),ff=int(metric(area,'CLB Registers')),
               bram=metric(area,'Block RAM Tile'),dsp=int(metric(area,'DSPs')),
               mhz=100,wns_ns=wns,whs_ns=whs,wpws_ns=wpws,sta='PASS' if min(wns,whs,wpws)>=0 else 'FAIL',
               rtl_cycles=cycles)
    if static_only:
        return row
    assert row['sta']=='PASS', f'{mode} fails 100 MHz timing'
    assert '--sdfmax /gate_tb/dut=timing.sdf' in read('xelab.log')
    sim = read('xsim.log')
    annotation = next(l for l in read('xelab.log').splitlines() if 'SDF backannotation was successful' in l)
    assert not re.search(r'Timing violation|violation detected|^ERROR:|^Fatal:',sim+'\n'+read('gate.log'),re.I|re.M)
    assert f'GATE_PASS 512 verified outputs and {cycles} marker-to-marker cycles' in sim
    gold = [int(s,16) for s in read('gold.hex').splitlines()]
    assert len(gold)==512
    check_trace(folder/'probes.vcd',gold,cycles)
    trace = read('probes.vcd')
    clock = re.search(r'\$var wire 1 (\S+) clk_IBUF_BUFG',trace)[1]
    rises = []
    for line in trace.splitlines():
        if line.startswith('#'):
            stamp = int(line[1:])
        # The global startup release can create a partial buffered clock
        # interval at 100 ns while testbench reset is asserted. Check every
        # active edge from reset release (20 falling edges plus 250 ps).
        if line=='1'+clock and stamp >= 200250:
            rises.append(stamp)
    assert len(rises)>cycles and set(b-a for a,b in zip(rises,rises[1:]))=={10000}
    row.update(sdf_cycles=cycles,checked=len(gold),violations=0)
    evidence = [annotation]+[l for l in sim.splitlines() if l.startswith('GATE_')]
    evidence += [read('gate_verdict.txt').strip(),'Clock period after reset 10000 ps. Timing violations detected 0.']
    for name in ('cpu.hex','gpu.hex','gold.hex','synth.dcp','routed.dcp','timing.sdf','timing.v','probes.vcd'):
        evidence.append(hashlib.sha256((folder/name).read_bytes()).hexdigest()+'  '+name)
    (out/(mode+'.txt')).write_text('\n'.join(evidence)+'\n')
    return row


if __name__=='__main__':
    out.mkdir(parents=True,exist_ok=True)
    with (out.parent/'runs.csv').open() as f:
        cases = {r['mode']:int(r['cycles']) for r in csv.DictReader(f)
                 if (r['kernel'],r['size'],r['jobs'],r['reuse'],r['blocks'])==('fir','128','4','1','0')}
    static_only = '--static' in sys.argv
    rows = [collect(m,cases[m],static_only) for m in ('uma','serial','overlap')]
    with (out/('static.csv' if static_only else 'summary.csv')).open('w') as f:
        w = csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    if not static_only:
        lines = ['# Post-route FIR results at 100 MHz', '',
                 '| Schedule | Clock cycles | Execution (µs) | Verified words | Timing violations |',
                 '|---|---:|---:|---:|---:|']
        for row, name in zip(rows, ('Global UMA','Serial DMA','Overlapping DMA')):
            lines.append(f"| [{name}]({row['mode']}.txt) | {row['sdf_cycles']:,} | "
                         f"{row['sdf_cycles']/row['mhz']:.2f} | {row['checked']}/512 | {row['violations']} |")
        uma, serial, overlap = (r['sdf_cycles'] for r in rows)
        lines += ['', '## Suggested results paragraph for IEEE Embedded Systems Letters', '',
                  'We implemented three firmware configurations of a RISC-V–SIMT system on the Kria K24 target '
                  'using Vivado 2025.2. At a common 100 MHz clock, maximum-delay post-route simulation of four '
                  '128-output FIR jobs reproduced all 1,536 reference values and the RTL execution intervals. '
                  f'Double buffering reduced serial DMA execution time by {100*(1-overlap/serial):.1f}% '
                  f'({serial:,} to {overlap:,} cycles). Global UMA reduced this interval by another '
                  f'{100*(1-uma/overlap):.1f}% ({uma:,} cycles), using {rows[0]["lut"]:,} LUTs and {rows[0]["bram"]:g} BRAM tiles, compared with '
                  f'{rows[2]["lut"]:,} LUTs and {rows[2]["bram"]:g} tiles for '
                  'the overlapping configuration. The measured interval includes launch, polling and required '
                  'data movement. It excludes input initialization and final validation.', '',
                  'All three routes met 100 MHz internal timing. XSim used default pulse filtering, which may suppress short glitches. '
                  'These are internal-clock simulations of one launch per job. The reuse crossover remains an RTL result. '
                  'No board measurements are included.', '',
                  '[Method and constraints](README.md) · [Combined measurements](summary.csv)']
        (out/'results.md').write_text('\n'.join(lines)+'\n')
