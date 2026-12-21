"""Run with the board's PYNQ Python as root after building kd240-demo."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / 'study'
RAM = Path('/dev/shm/kd240-fir')
FIRMWARE_PATH = Path('/sys/module/firmware_class/parameters/path')
DIGESTS = {
    'dual.bit': '78bf45e5b904cb96036c984bff0e7690bdb8ad72ae7a0cd439e6ff8b3911776b',
    'dual.hwh': '0a014056621e9875e04815a7093f72b9212eb6d6cc2cd2f00f8b5e3d440c2c57',
    'optical.bit': '1fea0d8e1e163f83f06921751b0b1d6faa1a385915305aec15707935e464606e',
    'optical.hwh': '3f3bd39b7da08e978435728bde6a50b324aba291b2df65cf87450348afcd21cb',
}


def main():
    if os.geteuid() or 'KD240' not in Path('/proc/device-tree/model').read_text():
        raise SystemExit('Requires root and a KD240')
    if FIRMWARE_PATH.read_text().strip():
        raise SystemExit('A custom kernel firmware directory is already active')
    from pynq import Overlay, Clocks
    from pynq.pl_server.embedded_device import bit2bin

    binary = HERE/'kd240-demo'
    if not os.access(binary, os.X_OK):
        raise SystemExit('Build kd240-demo first')
    for name, expected in DIGESTS.items():
        if hashlib.sha256((STUDY/name).read_bytes()).hexdigest() != expected:
            raise SystemExit(f'Unexpected overlay file: {name}')
    # Exclusive creation also prevents two instances from programming the FPGA.
    RAM.mkdir(mode=0o700)
    try:
        firmware = RAM/'firmware'
        firmware.mkdir()
        for name in ('dual', 'optical'):
            (firmware/f'{name}.bin').write_bytes(bit2bin((STUDY/f'{name}.bit').read_bytes()))
        shutil.copyfile(STUDY/'FIR_Comparison.ipynb', RAM/'ready.ipynb')
        overlay = Overlay(str(STUDY/'dual.bit'), download=False)
        overlay.clock_dict[0].update(enable=1, divisor0=15, divisor1=1)
        overlay.download()
        if not overlay.is_loaded() or abs(Clocks.fclk0_mhz-100) > 0.01:
            raise RuntimeError('Unexpected FPGA state or PL0 clock')
        subprocess.run([binary], cwd=RAM, check=True)
    finally:
        if FIRMWARE_PATH.read_text().strip() == str(RAM/'firmware'):
            FIRMWARE_PATH.write_text('\n')
        shutil.rmtree(RAM)


if __name__ == '__main__':
    main()
