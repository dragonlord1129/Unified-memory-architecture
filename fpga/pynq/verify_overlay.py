"""Check the KD240 FIR handoff and bitstream before copying to the board."""
from pathlib import Path
import hashlib
import sys
import xml.etree.ElementTree as ET


def verify(folder):
    tree = ET.parse(folder / 'uma.hwh')
    region = tree.find(".//MEMRANGE[@INSTANCE='uma_0']")
    if region is None or (int(region.get('BASEVALUE'), 0), int(region.get('HIGHVALUE'), 0)) != (
            0xA0000000, 0xA0000FFF):
        raise ValueError("Unexpected UMA address map")
    block = tree.find(".//MODULE[@INSTANCE='uma_0']")
    clock = block.find(".//PORT[@NAME='s_axi_aclk']")
    hz = int(clock.get('CLKFREQUENCY'))
    if not 99990000 <= hz <= 100010000:
        raise ValueError(f"Unexpected clock {hz}")
    reset = tree.find(".//MODULE[@INSTANCE='rst_100m']//PARAMETER[@NAME='C_EXT_RESET_HIGH']")
    if reset is None or reset.get('VALUE') != '0':
        raise ValueError("Invalid reset polarity")
    data = (folder / 'uma.bit').read_bytes()
    pos = 2 + int.from_bytes(data[:2], 'big') + 2
    fields = {}
    for key in b'abcde':
        if data[pos] != key:
            raise ValueError('Malformed bitstream header')
        width = 4 if key == ord('e') else 2
        size = int.from_bytes(data[pos+1:pos+1+width], 'big')
        pos += width + 1
        fields[chr(key)] = data[pos:pos+size]
        pos += size
    if pos != len(data) or b'k24' not in fields['b'].lower() or b'\xaa\x99\x55\x66' not in fields['e']:
        raise ValueError("Wrong part, missing sync word or truncated bitstream")
    print('Verified', fields['b'].rstrip(b'\0').decode(), hz, 'Hz', region.get('BASEVALUE'))
    with (folder/'SHA256SUMS').open('w') as out:
        for name in ('uma.bit', 'uma.hwh', 'benchmark.py', 'gold.hex', 'cpu.hex', 'gpu.hex'):
            print(hashlib.sha256((folder/name).read_bytes()).hexdigest(), ' ' + name, file=out)


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
