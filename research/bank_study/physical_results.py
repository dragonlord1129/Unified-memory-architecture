"""Extract the six matched Vivado runs. Preserve their source reports."""
import re
import shutil
from pathlib import Path
import pandas as pd

HERE=Path(__file__).resolve().parent
raw=HERE.parents[1]/'build/bank_physical'
dest=HERE/'results/physical'
dest.mkdir(exist_ok=True)
rows=[]
for d in sorted(raw.iterdir()):
    if not (d/'routed.dcp').exists():continue
    archive=dest/d.name
    archive.mkdir(exist_ok=True)
    for name in ('area.rpt','timing.rpt','route.rpt','drc.rpt','clock_sweep.csv','cpu.hex','gpu.hex','rtl_activity.rpt','vectorless.rpt','power_sim.log','activity.log'):
        if (d/name).exists():shutil.copyfile(d/name,archive/name)
    area=(d/'area.rpt').read_text()
    def used(label):
        return float(re.search(r'\|\s*'+label+r'\s*\|\s*([\d.]+)',area)[1])
    timing=(d/'timing.rpt').read_text()
    slacks=re.search(r'WNS\(ns\).*?\n[^\n]*\n\s*([\d. -]+)',timing)[1].split()
    sweep=pd.read_csv(d/'clock_sweep.csv')
    row={'mode':d.name,'lut':used('CLB LUTs'),'ff':used('CLB Registers'),'bram':used('Block RAM Tile'),'lutram':used('LUT as Memory'),'dsp':used('DSPs'),
         'wns':slacks[0],'tns':slacks[1],'whs':slacks[4],
         'pass_mhz':sweep.query('setup_ns>=0 and hold_ns>=0').mhz.max(),
         'fail_mhz':sweep.query('setup_ns<0 or hold_ns<0').mhz.min(),
         'path_from':re.search(r'Source:\s+(\S+)',timing)[1],'path_to':re.search(r'Destination:\s+(\S+)',timing)[1]}
    if (d/'rtl_activity.rpt').exists():
        log=(d/'power_sim.log').read_text()
        markers=re.findall(r'^POWER_MARK [12] (\d+)',log,re.M)
        cycles=int(re.search(r'^BENCH (\d+) 16 ',log,re.M)[1])
        assert (int(markers[1])-int(markers[0]))==10000*cycles
        row['cycles']=cycles
        row['window_ns']=cycles*10
        report=(d/'activity.log').read_text()
        matched,total=map(int,re.search(r'Design nets matched = (\d+) of (\d+)',report).groups())
        row.update(matched_nets=matched,unmatched_nets=total-matched,coverage_percent=100*matched/total)
        for file,tag in [('vectorless','default'),('rtl_activity','saif')]:
            power=(d/(file+'.rpt')).read_text()
            for metric,label in [('dynamic','Dynamic'),('static','Device Static'),('total','Total On-Chip Power')]:
                value=float(re.search(re.escape(label)+r' \(W\)\s*\|\s*([\d.]+)',power)[1])
                row[tag+'_'+metric+'_mw']=value*1000
                row[tag+'_'+metric+'_nj_job']=value*cycles*10
                row[tag+'_'+metric+'_nj_per_add']=value*cycles*10/16
    rows.append(row)
pd.DataFrame(rows).to_csv(dest.parent/'fpga.csv',index=False)
