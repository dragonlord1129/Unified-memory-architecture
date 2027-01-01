from pathlib import Path
import json,hashlib,shutil,sys
base=Path('build/v9/kit')
for version,folder in zip(['v5','v6','v8'],sys.argv[1:],strict=True):
    src=Path(folder)
    dst=base/version
    dst.mkdir(exist_ok=True,parents=True)
    manifest=Path('results/cal')/version/('capture/manifest.json' if version=='v5' else 'manifest.json')
    shutil.copyfile(manifest,dst/'manifest.json')
    for tag,items in json.loads(manifest.read_text()).items():
        for name,h in items.items():
            assert hashlib.sha256((src/name).read_bytes()).hexdigest()==h,name
            shutil.copyfile(src/name,dst/name)
        print(version,tag,'verified')
