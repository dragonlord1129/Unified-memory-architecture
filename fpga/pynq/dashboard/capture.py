"""Capture one optical run and verify the restored crossover on the direct link."""
import json
import os
from pathlib import Path
import http.client

base = 'http://' + os.getenv('BOARD_IP', '198.168.1.20') + ':9094'

def measure(name):
    client = http.client.HTTPConnection(base.split('//')[1], timeout=30)
    try:
        client.request('POST', '/' + name, headers={'Origin': base, 'X-KD': 'live'})
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f'{name} failed with status {response.status}')
        return json.load(response)
    finally:
        client.close()


def capture():
    optical = measure('optical')
    expected = json.loads(Path('../study/figures/measurements.json').read_text())
    for row, counts in zip(optical[1:4], expected['optical_counters'], strict=True):
        assert row[:2] == [counts[0], counts[6]]
        assert row[8:11] == counts[1:4]
        assert row[5:8] == [512, 0, 17974] and min(row[2:5]) > 0
    assert len(optical) == 6 and all(len(x) == 512 for x in optical[4:])
    cross = {}
    gold = [sum((1+17*j+i+t)*(2+j+t) for t in range(4)) for j in range(4) for i in range(128)]
    for n in (26, 27):
        pair = measure(str(n))
        assert [r[1] for r in pair] == [2899+2916*(n-1), 4638+2848*(n-1)]
        assert all(r[8:] == gold for r in pair)
        cross[str(n)] = pair
    assert all(b[0] == a[0]+1 for a,b in zip(cross['26'],cross['27']))
    Path('results').mkdir(exist_ok=True)
    Path('results/raw.json').write_text(json.dumps(dict(optical=optical, crossover=cross))+'\n')
    print(optical[:4], 'Both crossover settings verified')


if __name__ == '__main__':
    capture()
