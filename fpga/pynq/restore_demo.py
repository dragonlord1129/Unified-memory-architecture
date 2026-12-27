"""Recover the pinned, board-tested overlays from a full Git clone."""
import hashlib
from pathlib import Path
import subprocess

revision = '34a24d043ceac3ce1fc6689ed8da334b565cf53c'
root = Path(__file__).resolve().parents[2]
checks = {
    'dual.bit': '78bf45e5b904cb96036c984bff0e7690bdb8ad72ae7a0cd439e6ff8b3911776b',
    'dual.hwh': '0a014056621e9875e04815a7093f72b9212eb6d6cc2cd2f00f8b5e3d440c2c57',
    'optical.bit': '1fea0d8e1e163f83f06921751b0b1d6faa1a385915305aec15707935e464606e',
    'optical.hwh': '3f3bd39b7da08e978435728bde6a50b324aba291b2df65cf87450348afcd21cb'
}
for name, expected in checks.items():
    path = root / 'fpga/pynq/study' / name
    if path.exists():
        data = path.read_bytes()
    else:
        data = subprocess.check_output(['git', 'show', f'{revision}:{path.relative_to(root)}'], cwd=root)
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit(f'Unexpected digest for {path}. No overwrite attempted.')
    if not path.exists():
        with path.open('xb') as f:
            f.write(data)
    print('Verified', name)
