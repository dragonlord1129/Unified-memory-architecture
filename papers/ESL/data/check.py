from pathlib import Path
import os,json,csv,statistics
os.chdir(Path(__file__).parent)
d=json.load(open('measurements.json'))
rows=list(csv.DictReader(open('hardware_evidence.csv')))
assert len(rows)==21 and all(int(r['after'])-int(r['before'])==int(r['hardware_batches'])==512 for r in rows)
assert len(set(r['output_sha256'] for r in rows))==1
for name,t,c in zip(d['architectures'],d['host_ms'],d['optical_counters']):
 m=statistics.median(t)
 assert len(t)==6 and c[-1]-c[0]==9516*512
 print(name,'marker, full PL, host, residual (ms)',c[0]/99999,c[-1]/99999,m,m-c[-1]/99999)
