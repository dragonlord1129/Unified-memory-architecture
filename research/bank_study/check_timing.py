"""Parse routed reports and fail closed on missing metrics or negative slack."""
import csv
import re
import sys
from pathlib import Path


def slacks(path):
    text = path.read_text()
    header = re.search(r'^\s*WNS\(ns\).*WHS\(ns\).*WPWS\(ns\).*$', text, re.M)
    if not header:
        raise SystemExit(f'{path}: no design summary')
    fields = text[header.end():].splitlines()[2].split()
    return [float(fields[i]) for i in (0, 4, 8)]


def check(folder):
    for report in ('timing', 'pulse_width', 'area', 'power'):
        if not (folder/f'{report}.rpt').stat().st_size:
            raise SystemExit(f'{folder}: empty {report} report')
    slack = slacks(folder/'timing.rpt')
    print(folder, 'WNS WHS WPWS (ns)', *slack)
    area = (folder/'area.rpt').read_text()
    power = (folder/'power.rpt').read_text()

    def used(label, text=area):
        return float(re.search(r'\|\s*'+re.escape(label)+r'\s*\|\s*([\d.]+)', text)[1])

    tiles = used('Block RAM Tile')
    row = dict(mode=folder.name, lut=int(used('CLB LUTs')), ff=int(used('CLB Registers')),
               lut_memory=int(used('LUT as Memory')), bram_tiles=tiles,
               vectorless_w=used('Total On-Chip Power (W)', power),
               wns_ns=slack[0], whs_ns=slack[1], wpws_ns=slack[2])
    with (folder/'summary.csv').open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=row, lineterminator='\n')
        writer.writeheader()
        writer.writerow(row)
    if not all(s >= 0 for s in slack):
        raise SystemExit(f'{folder}: timing failed')
    if folder.name == 'split_sram_bram' and (tiles < 10 or used('RAMB18') < 16):
        raise SystemExit(f'Expected 16 block banks plus host RAM, got {tiles} tiles')


if __name__ == '__main__':
    for name in sys.argv[1:]:
        check(Path(name))
