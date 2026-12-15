"""Archive and summarize completed, oracle-checked routed functional activity runs."""
import csv
from pathlib import Path
import re
import shutil

here = Path(__file__).resolve().parent
base = here.parents[1]/'build/bank_gate/jobs'
out = here/'results'
rows = []
for mode in ('scalar','split','dma','uma','conservative','precise'):
    run=base/mode
    if not (run/'rtl_activity.rpt').is_file():
        continue
    log=(run/'gate.log').read_text()
    cycles=int(re.search(r'^GATE_PASS 16 verified outputs, (\d+) cycles$',log,re.M)[1])
    start=int(re.search(r'^GATE_START (\d+)',log,re.M)[1])
    end=int(re.search(r'^GATE_END (\d+)',log,re.M)[1])
    assert end-start==cycles
    report=(run/'rtl_activity.rpt').read_text()
    match=(run/'activity.log').read_text()
    good,total=map(int,re.search(r'Design nets matched = (\d+) of (\d+)',match).groups())
    def mw(label):
        return float(re.search(re.escape(label)+r' \(W\)\s*\|\s*([\d.]+)',report)[1])*1000
    dynamic=mw('Dynamic');static=mw('Device Static');power=mw('Total On-Chip Power')
    dest=out/'physical'/mode
    for source,target in [('rtl_activity.rpt','gate_activity.rpt'),('activity.log','gate_annotation.log'),('gate.log','gate_validation.log')]:
        shutil.copyfile(run/source,dest/target)
    rows.append(dict(mode=mode,cycles=cycles,window_ns=10*cycles,matched_nets=good,unmatched_nets=total-good,
                     coverage_percent=100*good/total,static_mw=static,dynamic_mw=dynamic,total_mw=power,
                     dynamic_nj_job=dynamic*cycles/100,total_nj_job=power*cycles/100,total_nj_per_output=power*cycles/1600))
if rows:
    with (out/'gate-power.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print(f'{len(rows)} verified routed activity reports')
