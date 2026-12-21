"""Generate publication figures and the table from a saved dashboard response."""
import csv
import json
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent / 'results'
capture = json.loads((out / 'raw.json').read_text())
opt = capture['optical']
labels = ['UMA', 'Serial DMA', 'Overlap DMA']
colors = ['#00796b', '#ad5524', '#3265ac']
ink = '#183447'
rows = []
for label, r in zip(labels, opt[1:4], strict=True):
    ms = median(r[2:5])/1000
    rows.append(dict(schedule=label, median_ms=ms, kSa_s=512/ms, fps=1000/ms,
                     correct=r[5], bit_errors=r[6], evm_percent=r[7]/10000,
                     core_cycles=r[0], full_fpga_ms=r[1]/100000,
                     gpu_percent=100*r[8]/r[0],
                     dma_overlap_percent=100*r[10]/r[9] if r[9] else None))
with (out / 'metrics.csv').open('w') as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)

plt.rcParams.update({'font.size': 10, 'text.color': ink, 'axes.labelcolor': ink,
                     'xtick.color': ink, 'ytick.color': ink, 'axes.edgecolor': '#d6e0e5',
                     'axes.spines.right': False, 'axes.spines.top': False,
                     'pdf.fonttype': 42})


def save(name, fig):
    for ext in ('png', 'pdf'):
        fig.savefig(out / f'{name}.{ext}', dpi=300, bbox_inches='tight')
    plt.close(fig)


fig, axes = plt.subplots(2, 2, figsize=(10, 6.9), layout='constrained')
fig.get_layout_engine().set(h_pad=0.14)
fig.suptitle('KD240   /   512-tap optical FIR on the native ARM driver', weight='bold', fontsize=16)
for ax, key, title in zip(axes.flat, ['median_ms','kSa_s','fps','full_fpga_ms'],
                          ['a   Median board latency (ms)', 'b   Complex throughput (kSa/s)',
                           'c   Frames per second', 'd   FPGA active time (ms)']):
    values = [r[key] for r in rows]
    bars = ax.barh(labels, values, height=.54, color=colors)
    ax.invert_yaxis()
    ax.set_xlim(0, max(values)*1.27)
    ax.set_title(title, loc='left', weight='bold', pad=9)
    ax.bar_label(bars, fmt='%.3f', padding=5)
    ax.set_axisbelow(True)
    ax.grid(axis='x', color='#e4ebef')
    ax.tick_params(length=0, pad=6)
save('performance', fig)

fig, axes = plt.subplots(1, 2, figsize=(9, 5.2), layout='constrained')
fig.get_layout_engine().set(h_pad=0.14)
fig.suptitle('QPSK recovery   /   800 km simulated fiber', weight='bold', fontsize=16)
for ax, points, color, title in zip(axes, opt[4:], ['#a64b1c', '#00796b'],
        ['a   Dispersed input · 254 bit errors', 'b   Overlap DMA · 0 bit errors']):
    z = [(v-5000)/1000 for v in points]
    ax.scatter(z[::2], z[1::2], s=13, color=color, alpha=.66)
    u = 2**-.5
    ax.scatter([-u,u,-u,u], [-u,-u,u,u], s=80, marker='+', color=ink, linewidths=1.3)
    ax.set(xlim=(-2.65,2.65), ylim=(-2.65,2.65), xlabel='In-phase', ylabel='Quadrature')
    ax.set_aspect('equal')
    ax.set_axisbelow(True)
    ax.grid(color='#e4ebef')
    ax.set_title(title, loc='left', weight='bold', pad=10)
save('recovery', fig)
