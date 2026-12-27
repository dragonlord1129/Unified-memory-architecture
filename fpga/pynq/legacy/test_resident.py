"""Exercise the loaded dual overlay repeatedly with no reconfiguration."""
import json
import statistics
from dual_fir import Resident, ROOT

board = Resident()
stamp = board.ol.timestamp
history = []
for idx,n in enumerate((26,27,27,26)*5,1):
    data=board.measure(n)
    assert data['timestamp']==stamp and board.ol.is_loaded()
    for mode, entry in data['designs'].items():
        assert entry['batch']==idx and entry['stats']==board.spec['rtl'][f'{mode}_{n}']
        assert entry['stats']['cycles']==entry['prediction']
        assert entry['samples']==board.gold
    assert data['gap']==(39 if n==26 else -29)
    history.append(data)
    print(idx,n,data['gap'],round(data['readback_ms'],2))
(ROOT/'resident_runs.json').write_text(json.dumps(history))
ms=[d['readback_ms'] for d in history]
print('Pair ms min/median/max',min(ms),statistics.median(ms),max(ms))
