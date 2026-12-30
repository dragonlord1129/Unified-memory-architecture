"""Time OLS and odd-pair calibration in the same shuffled five-round sweep."""
from pathlib import Path
import sys,os,time,csv,statistics,random,tempfile,platform,subprocess,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v5'))
from wall import once,verify,OUT
verify()
folder=OUT.parents[1]/'v6/cost'
if len(sys.argv)>1:
    folder=Path(sys.argv[1])
    folder.mkdir(exist_ok=False,parents=True)
    os.environ['CAL_WORKERS']='6'
    rng=random.Random(1927)
    (folder/'machine.json').write_text(json.dumps(dict(cpu=next(x.split(':')[-1].strip() for x in Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name')),workers=6,python=platform.python_version(),verilator=subprocess.check_output(['verilator','--version'],text=True).strip()),indent=2))
    with tempfile.TemporaryDirectory() as tmp,(folder/'wall.csv').open('x') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['round','position','method','simulations','seconds'])
        for i in range(5):
            methods=['odd','ols','direct']
            rng.shuffle(methods)
            for j,m in enumerate(methods):
                n,t=once(m,Path(tmp)/'runs.csv')
                w.writerow([i+1,j+1,m,n,t])
                f.flush()
rows=list(csv.DictReader((folder/'wall.csv').open()))
assert len(rows)==15
for m,n in [('odd',216),('ols',324),('direct',756)]:
    a=[r for r in rows if r['method']==m]
    assert len(a)==5 and {int(x['simulations']) for x in a}=={n} and {int(x['round']) for x in a}==set(range(1,6))
    times=[float(x['seconds']) for x in a]
    print(m,n,min(times),statistics.median(times),max(times))
