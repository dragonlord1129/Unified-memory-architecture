"""Render publication tables from the checked per-case cycle counters."""
from pathlib import Path
import csv

raw=list(csv.DictReader((Path(__file__).parent/'results/cycles.csv').open()))
results={(r['kernel'],int(r['size']),r['mode']):{k:int(v) for k,v in r.items() if k not in ['kernel','mode']}
         for r in raw}
print('| Workload | SRAM bytes used | Scalar cycles | Split + copy cycles | UMA cycles | Scalar / UMA | Split / UMA |')
print('|---|---:|---:|---:|---:|---:|---:|')
for kernel,size in [('add',1),('add',16),('dot',16),('mat4',4),('mat16',16),('fir',512),('xcorr',512),('stride',512)]:
    u=results[kernel,size,'uma']
    cycles=u['cycles']
    s=results[kernel,size,'scalar']['cycles'];d=results[kernel,size,'split']['cycles']
    print(f"| {kernel} ({size}) | {u['working_bytes']:,} | {s:,} | {d:,} | {cycles:,} | {s/cycles:.2f}× | {d/cycles:.2f}× |")
print('\n| UMA workload | Enabled / issued lanes | Enabled lane-issues / busy slots | Store word density | CPU / GPU wait cycles | CPU / GPU lost grants |')
print('|---|---:|---:|---:|---:|---:|')
for kernel,size in [('mat16',16),('fir',512),('xcorr',512),('stride',512)]:
    r=results[kernel,size,'uma']
    print(f"| {kernel} | {r['active_lanes']}/{r['lane_slots']} | {r['active_lanes']/(16*r['busy_cycles']):.1%} | "
          f"{r['store_words']}/{16*r['store_lines']} | {r['cpu_wait']} / {r['gpu_wait']} | "
          f"{r['cpu_lost_grant']} / {r['gpu_lost_grant']} |")
