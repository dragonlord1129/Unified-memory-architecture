"""Audit retained implementation and board evidence without Vivado, FPGA or network."""
import csv
import json
from pathlib import Path
from statistics import median

from compare import review
from release import CASES, ROOT, digest, require, verify_reports

base = ROOT / 'results/cal'
board = base / 'kd240'
capture = board / 'capture'
vivado = base / 'vivado'


def read_csv(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


def main():
    if not __debug__:
        raise RuntimeError('Run without -O so the independent counter checks are active')
    manifest = json.loads((board / 'manifest.json').read_text())
    images = read_csv(vivado / 'implementation.csv')
    logs = sorted(capture.glob('*.jsonl'))
    require(len(images) == len(logs) == len(CASES) == 11, 'Incomplete image set')
    require(set(manifest) == set(CASES) == {x['image'] for x in images}
            == {p.stem for p in logs}, 'Image names')
    require(len({x['bit_sha256'] for x in images}) == 11, 'Repeated bitstream fingerprint')
    values = {}
    for image in images:
        name = image['image']
        stats = verify_reports(vivado / 'reports' / name)
        require(all(str(v) == image[k] for k, v in stats.items()), name + ' reports')
        hashes = manifest[name]['sha256']
        ref = board / 'expected' / (name + '.json')
        require(digest(ref) == hashes[f'overlays/{name}.json'], name + ' reference')
        with (capture / (name + '.jsonl')).open() as f:
            meta = json.loads(next(f))
            require(meta['name'] == name and 'KD240' in meta['board'], name + ' board')
            require(meta['bit_sha256'] == image['bit_sha256'] == hashes[f'overlays/{name}.bit'],
                    name + ' bitstream record')
            prev = {}
            for line in f:
                t = json.loads(line)
                s, cmd = t['split'], t['command']
                require(prev.get(s, t['before']) == t['before'], name + ' sequence')
                prev[s] = t['after']
                k = (name, s, cmd, t['round'])
                require(k not in values and t['round'] in range(1, 31), name + ' trial')
                values[k] = t
    review(logs)
    trials = read_csv(capture / 'trials.csv')
    require(len(values) == len(trials) == 1320, 'Trial count')
    groups = {}
    for row in trials:
        k = (row['image'], int(row['architecture'] == 'Overlap DMA'), int(row['bank']), int(row['round']))
        t = values.pop(k)
        require(t['stats'] == [int(row[f]) for f in list(row)[7:]]
                and float(row['host_ms']) == t['host_ms'] and int(row['reuse']) == t['reuse'], str(k))
        groups.setdefault(k[:3], []).append(t['host_ms'])
    for row in read_csv(capture / 'summary.csv'):
        k = (row['image'], int(row['architecture'] == 'Overlap DMA'), int(row['bank']))
        ts = groups.pop(k)
        require(len(ts) == 30 and median(ts) == float(row['host_ms_median']), str(k))
    require(not groups and not values, 'Missing rows')
    print('PASS: 44 routed reports, 11 image records, 1,320 trial logs and 44 host medians')


if __name__ == '__main__':
    main()
