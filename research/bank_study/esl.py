"""Matched clean polling sweep with one additional FIR contention experiment."""
import csv
from run import BUILD, ROOT, run
from overlap import bounds

out = ROOT/'results/benchmarks'
out.mkdir(parents=True, exist_ok=True)
BUILD.mkdir(parents=True, exist_ok=True)


def save(name, rows):
    with (out/name).open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def cases():
    for kernel in ('fir', 'xcorr', 'stride'):
        for size in (32, 64, 128, 256, 512):
            yield kernel, size, 1, 'status'
    for reuse in (1, 2, 4, 8, 16, 32):
        yield 'mat16', 16, reuse, 'status'
    yield 'fir', 512, 1, 'mixed'


rows, comparisons = [], []
for k, n, repeats, policy in cases():
    group = {}
    for mode in ('uma', 'dma', 'precise'):
        row = run((k, n, mode, policy, 4 if policy == 'mixed' else 1, repeats, 0, 0))
        row['end_to_end'] = row['pre_marker'] + row['cycles'] + row['post_marker']
        group[mode] = row
        rows.append(row)
    global_row, dma, precise = group.values()
    comparisons.append(dict(kernel=k, size=n, reuse=repeats, policy=policy,
        global_cycles=global_row['cycles'], precise_cycles=precise['cycles'],
        speedup=dma['cycles']/global_row['cycles'],
        end_to_end_speedup=dma['end_to_end']/global_row['end_to_end'],
        **bounds(dma)))
    print(k, n, repeats, policy, comparisons[-1]['speedup'], flush=True)
save('cycles.csv', rows)
save('comparison.csv', comparisons)
