"""Build the standalone ARM64 service in a private staging directory."""
import argparse
import hashlib
import ipaddress
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / 'study'


def vectors():
    # Reuse the two published, pure NumPy cells. Reject edited code before execution.
    cells = json.loads((STUDY / 'FIR_Comparison.ipynb').read_text())['cells']
    code = '\n'.join(''.join(cells[i]['source']) for i in (22, 25))
    if hashlib.sha256(code.encode()).hexdigest() != '581822445140bb89d1163b9444fc932e7490a98eda7e1dfd1b9cf8ede0474021':
        raise ValueError('Review changes to the optical vector cells before building')

    def require(ok, message):
        if not ok:
            raise ValueError(message)

    env = dict(np=np, require=require)
    exec(code, env)
    digest = hashlib.sha256(env['reference'].astype('<i8').tobytes()).hexdigest()
    if digest != '7c3a77e5ca0c6ef95685df37fbc97e93346503875be734190cab5816880fca8c':
        raise ValueError('Optical test vector differs from the audited hardware run')
    scale = env['sx'] * env['sh']
    parts = env['components']
    arrays = dict(x=env['xq'], h=env['hq'], target=parts(env['target'])*scale,
                  impaired=parts(env['impaired']))
    lines = []
    for name, data in arrays.items():
        dtype = 'signed char' if name in ('x', 'h') else 'float'
        values = json.dumps(data.tolist()).replace('[', '{').replace(']', '}')
        lines.append(f'static const {dtype} {name}[2][{data.shape[1]}]={values};')
    return '\n'.join(lines) + f'\n#define SCALE {scale}\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cc', default='gcc')
    parser.add_argument('--ram-dir', default='/dev/shm/kd240-fir')
    parser.add_argument('--board', type=ipaddress.IPv4Address, default='198.168.1.20')
    parser.add_argument('--client', type=ipaddress.IPv4Address, default='198.168.1.10')
    parser.add_argument('--output', type=Path, default=Path('kd240-demo'))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as path:
        folder = Path(path)
        (folder/'input.h').write_text(vectors())
        (folder/'page.h').write_text(json.dumps((HERE/'page.html').read_text(), ensure_ascii=False))
        shutil.copy(HERE/'optical.h', folder)
        shutil.copy(HERE/'demo.c', folder)
        subprocess.run([args.cc, '-Os', '-fno-math-errno', '-nostdlib', '-static',
                        '-fno-stack-protector', '-fno-builtin', '-fno-pie', '-no-pie',
                        '-Wl,-z,max-page-size=4096', '-Wl,--build-id=none', '-s',
                        f'-DFIRMWARE_DIR="{args.ram_dir}/firmware"',
                        f'-DHOST="{args.board}:9094"',
                        f'-DBOARD_ADDR={int.from_bytes(args.board.packed,"little")}U',
                        f'-DCLIENT_ADDR={int.from_bytes(args.client.packed,"little")}U',
                        'demo.c', '-o', str(args.output.resolve())], cwd=folder, check=True)
    print('Built', args.output, 'for', args.board, 'from', args.client)


if __name__ == '__main__':
    main()
