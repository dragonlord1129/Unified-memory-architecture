"""Exercise the scoreboard with deliberately corrupted images."""
from measure import BUILD
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

with TemporaryDirectory(dir=BUILD) as folder:
    path = Path(folder)
    demo = BUILD/'demo/overlap-1'
    for name in ('cpu.hex','gpu.hex','gold.hex'):
        (path/name).write_bytes((demo/name).read_bytes())
    gold = (path/'gold.hex').read_text().splitlines()
    gold[-1] = 'ffffffff'
    (path/'gold.hex').write_text('\n'.join(gold)+'\n')
    proc = subprocess.run([BUILD/'m1/Vstream_tb','+J=4','+P=272','+I=135','+O=128','+R=1'],
                          cwd=path,capture_output=True,text=True)
    if proc.returncode==0 or 'bad intermediate GPU output' not in proc.stdout+proc.stderr:
        raise RuntimeError('scoreboard failed to detect wrong final job')
    print('PASS corrupted job rejected')
