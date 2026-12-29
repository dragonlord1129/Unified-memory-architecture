"""Assemble the verified KD240 revalidation bundle without publishing bitstreams."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile

import notebook
import release
from revalidate import CASES, OUT, audit, digest, require


def package(base, dest):
    audit(builds_only=True)
    release.BASE = base
    archive = Path(str(dest)+'.zip')
    require(not dest.exists() and not archive.exists(), 'Choose a new destination')
    release.release(dest, list(CASES))
    notebook.make(dest)
    nb = json.loads((dest/'KD240_CAL.ipynb').read_text())
    for cell in nb['cells']:
        if cell['cell_type']=='code':
            compile(''.join(cell['source']), 'KD240_CAL.ipynb', 'exec')
    for tag in [*CASES,'mix_switch_off']:
        meta = json.loads((OUT/'reports'/tag/'build.json').read_text())['meta']
        for name,field in [('uma.bit','bit'),('uma.hwh','hwh'),('expected.json','expected')]:
            if tag in CASES:
                p = dest/'overlays'/(tag+Path(name).suffix)
            else:
                p = dest/'counter_off'/name
                p.parent.mkdir(exist_ok=True)
                shutil.copyfile(base/tag/name,p)
            require(digest(p)==meta[field+'_sha256'], 'Artifact mismatch '+str(p))
    shutil.copyfile(Path(__file__).with_name('verify.py'),dest/'counter_off/verify.py')
    shutil.copyfile(OUT/'implementation.csv',dest/'all_12_images.csv')
    (dest/'README.md').write_text("""# KD240 refactored RTL

Extract the entire archive in a writable KD240 Jupyter directory. Stop other FPGA clients.
Run KD240_CAL.ipynb with the PYNQ kernel for all eleven standard overlays. Keep the overlays
folder beside the notebook. Each run creates a new capture directory and ZIP.

For the separate instrumentation control, run python3 verify.py from counter_off in the
PYNQ environment after the main notebook completes. It writes a fresh JSONL and leaves the
counter-disabled overlay active. Both procedures program the FPGA. Target PL0 is 100 MHz.

The optical driver experiment uses a different overlay. No optical files are included here.
""")
    files = sorted(p for p in dest.rglob('*') if p.is_file())
    (dest/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.relative_to(dest)}\n' for p in files))
    shutil.make_archive(str(dest),'zip',dest)
    with ZipFile(archive) as z:
        require(z.testzip() is None,'ZIP integrity')
        require(sum(n.endswith('.bit') for n in z.namelist())==12,'Incomplete ZIP')
        for path in files:
            require(hashlib.sha256(z.read(str(path.relative_to(dest)))).hexdigest()==digest(path),str(path))
    print(archive, digest(archive))


if __name__=='__main__':
    package(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
