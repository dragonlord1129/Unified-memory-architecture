"""Retrospective comparison on frozen target grids. Run from any directory.

No extra simulations are performed. All decisions and thresholds use integer
arithmetic. Only reported rates and errors are rounded. Run with --save to
regenerate CSVs, or without arguments to check the archived results.
"""
import argparse
import csv
import io
import math
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

DATA = Path(__file__).resolve().parents[3] / 'results/cal'
SOURCES = {
    'A': ['rtl/alternate', 'rtl/triple'],
    'C': ['v5/priority'],
    'S': ['v8/processor'],
}
# Original reuse counts per profile, excluding calibration.
TARGETS = {2: (5, 8, 13, 22, 33, 48, 65, 94),
           3: (9, 10, 11, 12, 13, 14, 31, 62, 93)}


def load(source):
    times = {}
    for stem in SOURCES[source]:
        with (DATA / (stem + '.csv')).open() as stream:
            for row in csv.DictReader(stream):
                p = {'alternate': 2, 'triple': 3}[row['pattern']]
                cfg = tuple(int(row[k]) for k in ('n', 'jobs', 'blocks', 'gap'))
                key = ((row['kernel'], p, *cfg), int(row['pace']),
                       int(row['mode']), int(row['reuse']))
                assert key not in times
                times[key] = int(row['cycles'])
    assert len(times) == (2016 if source == 'S' else 2688)
    return times


def decisions(source):
    times = load(source)
    # The nonpipelined CPU was tested with precise sharing and DMA only.
    modes = (1, 2) if source == 'S' else (0, 1, 2)
    profiles = sorted({(cfg, pace) for cfg, pace, mode, r in times if mode == 2})
    assert len(profiles) == 96
    for cfg, pace in profiles:
        kernel, p, n, jobs, blocks, gap = cfg
        period = math.lcm(p, 2)
        obs = {r: [times[cfg, pace if m == 2 else 0, m, r] for m in modes]
               for r in (*range(2, period + 3), *TARGETS[p])}
        methods = [('adjacent', 2, 1), ('cpu_pair', 2, p), ('joint_pair', 2, period),
                   ('cpu_totals', 2, p), ('matched_totals', 2, period)]
        # All further p-separated pairs in the common [2, 2+L] window.
        for i in range(3, 3 + period - p):
            methods.append((f'offset_{i}_{i+p}', i, p))
        for r in TARGETS[p]:
            actual = obs[r]
            for name, start, span in methods:
                anchor = 3 + (r-3) % span if name.endswith('_totals') else start
                # Each predicted time has common denominator span.
                pred = [span*t + (r-anchor)*(v-u) for t, u, v in
                        zip(obs[anchor], obs[start], obs[start+span])]
                pick = pred.index(min(pred))  # G before P before D on ties.
                loss = actual[pick] - min(actual)
                err = max(abs(y-span*t) for y, t in zip(pred, actual))
                if name == 'matched_totals':
                    assert err == 0
                actual_gap = actual[-1] - min(actual[:-1])
                pred_gap_num = pred[-1] - min(pred[:-1])
                yield dict(source=source, kernel=kernel, p=p, n=n, jobs=jobs, blocks=blocks,
                           gap=gap, pace=pace, R=r, method=name, first=start, last=start+span,
                           anchor=anchor, winner='GPD'[modes[actual.index(min(actual))]],
                           pick='GPD'[modes[pick]], fastest=min(actual), excess=loss,
                           actual_gap=actual_gap, predicted_gap_num=pred_gap_num,
                           max_error_num=err, denominator=span)


def summary(group, name, rows):
    misses = [r for r in rows if r['excess']]
    large = [r for r in rows if 20*r['excess'] > r['fastest']]

    def count(items):
        return len({(r['source'], r['kernel'], r['p'], r['n'], r['jobs'],
                     r['blocks'], r['gap'], r['pace']) for r in items})

    worst = max(Fraction(100*r['excess'], r['fastest']) for r in rows)
    error = max(Fraction(r['max_error_num'], r['denominator']) for r in rows)
    return dict(group=group, method=name, targets=len(rows), misses=len(misses),
                over_5pct=len(large), profiles=count(rows), missed_profiles=count(misses),
                over_5pct_profiles=count(large), lost_cycles=sum(r['excess'] for r in rows),
                max_loss_pct=f'{float(worst):.8f}', max_error_cycles=f'{float(error):.6f}',
                inexact_targets=sum(bool(r['max_error_num']) for r in rows))


def archive(filename, rows, save):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=rows[0], lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    out = DATA / 'v10' / filename
    if save:
        out.parent.mkdir(exist_ok=True, parents=True)
        out.write_text(buf.getvalue())
    else:
        assert out.read_text() == buf.getvalue(), out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save', action='store_true')
    save = parser.parse_args().save
    groups = defaultdict(list)
    misses = []
    for source in SOURCES:
        for r in decisions(source):
            scope = 'serial' if source == 'S' else 'pipeline'
            p, method = r['p'], r['method']
            for group in [scope, f'{scope}_p{p}', f'{source}_p{p}']:
                groups[group, method].append(r)
            if method == 'adjacent' and scope == 'pipeline':
                groups['kernel_' + r['kernel'], method].append(r)
            if r['excess']:
                misses.append(r)
    results = [summary(*key, group) for key, group in sorted(groups.items())]
    expected = {
        'pipeline': [126, 3, 2, 0, 0], 'serial': [116, 4, 3, 1, 0],
    }
    for group, expected_misses in expected.items():
        methods = ('adjacent', 'cpu_pair', 'joint_pair', 'cpu_totals', 'matched_totals')
        for method, count in zip(methods, expected_misses):
            values = groups[group, method]
            assert len(values) == (816 if group == 'serial' else 1632)
            assert sum(v['excess'] > 0 for v in values) == count
    for r in results:
        if r['group'] in ('pipeline', 'serial'):
            print(r['group'], r['method'], f"{r['misses']}/{r['targets']}",
                  'max penalty', r['max_loss_pct'], '%', 'max error', r['max_error_cycles'])
    archive('pairs.csv', results, save)
    archive('pairs_misses.csv', misses, save)


if __name__ == '__main__':
    main()
