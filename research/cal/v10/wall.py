"""Paired wall times on the two original alternating-priority periodic sweeps.

From the project root, run bash research/cal/build.sh, then
python3 -B research/cal/v10/wall.py --run build/v10/wall-new.csv
Pass a path without --run to audit an existing result, or omit it for the archive.
"""
import argparse
import csv
import os
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'v5'))
from wall_periodic import profile_data, key, load, run

OUT = run.OUT.parent / 'v10' / 'wall.csv'
ROUNDS = 5
PLAN = {}
for phase in ('alternate', 'triple'):
    L, profiles, targets, archive = profile_data(phase)
    PLAN[phase, 'joint_pair'] = (2, L + 2)
    PLAN[phase, 'matched'] = tuple(range(2, L + 3))
    PLAN[phase, 'direct'] = tuple(targets)
    if phase == 'triple':
        PLAN[phase, 'cpu_pair'] = (2, 5)
        PLAN[phase, 'cpu_totals'] = (2, 3, 4, 5)


def plan():
    rng = random.Random(71031)
    for rnd in range(1, ROUNDS + 1):
        order = list(PLAN)
        rng.shuffle(order)
        for pos, (phase, method) in enumerate(order, 1):
            yield rnd, pos, phase, method


def predict(data, phase, method, profiles, targets):
    counts = PLAN[phase, method]
    step = counts[-1] - 2
    for p in profiles:
        for r in targets:
            anchor = 2 if method.endswith('_pair') else 3 + (r - 3) % step
            pred = []
            for m in range(3):
                def t(i):
                    return data[key(p, i, m)]
                # Scale by the step to avoid floating point tie-breaking.
                v = step * t(r) if method == 'direct' else (
                    step * t(anchor) + (r - anchor) * (t(2 + step) - t(2)))
                pred.append(v)
            yield p, r, pred.index(min(pred)), pred, step


def check(archive, predictions):
    loss, error = [], []
    for p, r, pick, pred, step in predictions:
        true = [archive[key(p, r, m)] for m in range(3)]
        loss.append(100 * (true[pick] - min(true)) / min(true))
        error.extend(abs(a - b * step) / step for a, b in zip(pred, true))
    return len(loss), sum(x > 0 for x in loss), max(loss), max(error)


def measure(phase, method, path):
    _, profiles, targets, archived = profile_data(phase)
    start = time.perf_counter_ns()
    grid = sorted({key(p, r, m) for r in PLAN[phase, method]
                   for p in profiles for m in range(3)})
    run.sweep(grid, path)
    data = load(path)
    predictions = list(predict(data, phase, method, profiles, targets))
    elapsed = (time.perf_counter_ns() - start) / 1e9
    # Audit archived expectations after timing. Each simulator run still
    # executes the full intermediate-output, transfer and readback checks.
    assert set(data) == set(grid) and all(archived[k] == v for k, v in data.items())
    return len(grid), elapsed, *check(archived, predictions)


def collect(dest):
    os.environ['CAL_WORKERS'] = '6'
    scratch = run.BUILD.parent / 'v10' / 'wall'
    scratch.mkdir(exist_ok=True, parents=True)
    with dest.open('x') as stream:
        w = csv.writer(stream, lineterminator='\n')
        w.writerow('round position phase method simulations seconds targets misses max_loss_pct max_error_cycles'.split())
        for rnd, pos, phase, method in plan():
            values = measure(phase, method, scratch / f'{rnd}-{pos}.csv')
            w.writerow([rnd, pos, phase, method, *values])
            stream.flush()
            print('trial', rnd, pos, phase, method, *values, flush=True)


def audit(path):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    timing = {k: [] for k in PLAN}
    scores = {}
    for row, (rnd, pos, phase, method) in zip(rows, plan(), strict=True):
        assert (int(row['round']), int(row['position']), row['phase'], row['method']) == (rnd, pos, phase, method)
        k = phase, method
        if k not in scores:
            _, profiles, targets, archived = profile_data(phase)
            scores[k] = check(archived, predict(archived, phase, method, profiles, targets))
        assert scores[k] == tuple(float(row[f]) for f in ('targets','misses','max_loss_pct','max_error_cycles'))
        assert int(row['simulations']) == 96 * len(PLAN[k]) and float(row['seconds']) > 0
        timing[k].append(float(row['seconds']))
    for k, samples in timing.items():
        phase, method = k
        direct = timing[phase, 'direct']
        med = statistics.median(samples)
        speed = statistics.median(direct) / med
        ratios = [x/y for x, y in zip(direct, samples)]
        print(phase, method, 'trials', len(samples), 'runs', 96 * len(PLAN[k]), 'min/median/max s',
              *(round(x, 5) for x in (min(samples), med, max(samples))), 'ratio of medians', round(speed, 3),
              'median paired ratio', round(statistics.median(ratios), 3), 'targets/misses/max %/max cycles', *scores[k])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('path', type=Path, nargs='?', default=OUT)
    args = parser.parse_args()
    if args.run:
        collect(args.path)
    audit(args.path)
