"""Verify relationships between the archived simulator and FPGA measurements."""
import re
from pathlib import Path

import pandas as pd

study = Path(__file__).resolve().parent
results = study/'results'
historical = pd.read_csv(study/'original/cycles.csv')
assert (study/'original/cycles.csv').read_bytes() == (study.parent/'results/cycles.csv').read_bytes()
full = pd.read_csv(results/'full.csv')
assert full.id.is_unique and (full.checked > 0).all()
for hist in historical.itertuples(index=False):
    policy = 'status' if hist.mode == 'scalar' else 'legacy'
    case = full.query('kernel==@hist.kernel and size==@hist.size and mode==@hist.mode and policy==@policy and traffic==1 and reuse==1 and offset==0 and bank==0')
    assert len(case)==1
    for field in historical.columns:
        assert case.iloc[0][field]==getattr(hist,field),(hist.kernel,hist.size,hist.mode,field)
assert (full.cpu_accepted <= full.cpu_offered).all()
assert (full.conflicts <= full.eligible).all() and (full.eligible <= full.both_valid).all()
precise=full.query("mode=='precise'")
assert (precise.dual == precise.eligible-precise.conflicts).all()
assert (full.query("mode in ['uma','scalar','dma','split']").dual==0).all()
dma = full.query("mode=='dma'")
assert (dma.dma_h2d+dma.dma_d2h==dma.dma_busy).all()
assert (dma.dma_writes==dma.dma_reads).all()
keys=['kernel','size','traffic','policy','reuse','offset','bank']
paired=dma.merge(full.query("mode=='split'"),on=keys,validate='one_to_one')
assert (paired.dma_writes_x==paired.copy_words_y).all()
assert (full.read_words<=16*full.read_lines).all()
assert (full.store_words<=16*full.store_lines).all()
assert (full.active_lanes<=full.lane_slots).all()
fpga=pd.read_csv(results/'fpga.csv')
for row in fpga.itertuples():
    assert row.cycles == full.query("kernel=='add' and size==16 and mode==@row.mode and policy=='status'").iloc[0].cycles
    assert row.window_ns==10*row.cycles
    assert abs(row.saif_total_nj_job-row.saif_total_mw*row.window_ns/1000)<1e-8
    raw=(results/'physical'/row.mode/'route.rpt').read_text()
    assert re.search(r'nets with routing errors\.+\s*:\s*0\s*:',raw)
gate=pd.read_csv(results/'gate-power.csv')
assert gate['mode'].is_unique and set(gate['mode'])==set(fpga['mode'])
for row in gate.itertuples():
    rtl=fpga.set_index('mode').loc[row.mode]
    assert row.cycles==rtl.cycles and row.window_ns==rtl.window_ns
    assert row.matched_nets+row.unmatched_nets==rtl.matched_nets+rtl.unmatched_nets
    assert abs(row.total_nj_per_output-row.total_mw*row.window_ns/16000)<1e-8
    log=(results/'physical'/row.mode/'gate_validation.log').read_text()
    assert f'GATE_PASS 16 verified outputs, {row.cycles} cycles' in log
for md in (study/'README.md',study/'CHECKLIST.md',study/'related-work.md'):
    for path in re.findall(r'\]\(([^)]+)\)',md.read_text()):
        if '://' not in path and not path.startswith('#'):
            assert (md.parent/path.split('#')[0]).exists(),(md.name,path)
print(f'PASS {len(historical)} historical records, {len(full)} SoC rows, {len(paired)} matched copy volumes, {len(fpga)} matched RTL/routed addition and power cross-checks and local report links')
