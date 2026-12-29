"""Build a standalone read-only dashboard from the verified KD240 run."""
import csv
import json
from pathlib import Path
from statistics import median
import sys

from revalidate import OUT, audit, require


def generate(destination):
    audit()
    with (OUT/'implementation.csv').open() as f:
        rows = list(csv.DictReader(f))
    board = set()
    for row in rows:
        with (OUT/'capture'/(row['image']+'.jsonl')).open() as f:
            meta = json.loads(next(f))
            trials = [json.loads(line) for line in f]
        board.add((meta['board'],meta['pynq'],meta['clock_mhz']))
        row['batches'] = len(trials)
        row['words'] = sum(t['stats'][5] for t in trials)
        row['pairs'] = []
        for cmd in (26,27):
            group = [t for t in trials if t['command']==cmd]
            cycles = []
            for split in (0,1):
                values = [t['stats'][0] for t in group if t['split']==split]
                require(len(values)==30 and len(set(values))==1, 'Marker variation')
                cycles.append(values[0])
            row['pairs'].append(dict(r=group[0]['reuse'],shared=cycles[0],dma=cycles[1],
                                     gap=cycles[1]-cycles[0]))
    require(len(board)==1,'Multiple board settings')
    frames = json.loads((OUT/'frames.json').read_text())
    samples = frames['samples']
    require(len(samples)==24 and frames['model']==next(iter(board))[0],'Optical run')
    optical = {m:median(t['times'][m]['ns'] for t in samples)/1e6 for m in samples[0]['times']}
    data = dict(rows=rows, board=next(iter(board)), optical=optical)
    template = Path(__file__).with_suffix('.html').read_text()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(template.replace('/*CAPTURE*/null',json.dumps(data).replace('<',r'\u003c')))
    print(destination)


if __name__=='__main__':
    generate(Path(sys.argv[1]))
