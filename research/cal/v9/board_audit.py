"""Compare every saved v9 measurement with its independent prior capture."""
import json
from pathlib import Path

base = Path('results/cal')
total = words = conditions = 0

def read(path):
    header, *rows = map(json.loads, path.read_text().splitlines())
    assert abs(header['clock_mhz'] - 100) < 0.1
    out = {}
    for row in rows:
        key = row['split'], row['command'], row['round']
        assert key not in out
        assert (row['after'] - row['before']) % 2**32 == 1
        out[key] = row['reuse'], row['stats'], row['words_sha256']
    return header['sha256'], out

for version in ('v5', 'v6', 'v8'):
    for prior in sorted((base/version/'capture').glob('*.jsonl')):
        new = base/'v9/capture'/version/prior.name
        hashes, data = read(new)
        assert (hashes, data) == read(prior), new
        keys = {k[:2] for k in data}
        for key in keys:
            assert all(data[*key, i] == data[*key, 1] for i in range(1, 31))
        assert len(data) == 30 * len(keys)
        conditions += len(keys)
        total += len(data)
        words += len(data) * (512 if version == 'v5' else 320)
assert (conditions,total,words) == (52,1560,660480)
print(conditions, 'settings match across', total, 'batches and', words, 'output words')
