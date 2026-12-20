"""Independent jobs, two alternating device slots, and checked CPU work."""
import csv
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from firmware import MARK, ROOT, RV, gpu, layout, load, store

OUT = ROOT/'results/stream'
BUILD = ROOT/'build/stream'
MODES = ('uma', 'serial', 'overlap')
FIELDS = 'cycles total gpu dma simultaneous device_words_during_gpu words checked'.split()


def program(k, n, jobs, reuse, blocks, mode):
    a, b, c = layout(k, n)
    pitch = (a+b+c+15)//16*16
    if (k not in ('fir','add','mat16','xcorr') or n%16 or
            (k=='xcorr' and n%32) or (k=='mat16' and n!=16) or
            not 1 <= jobs <= 8 or not 1 <= reuse <= 256 or
            not 0 <= blocks <= 1024 or mode not in MODES or
            jobs*pitch > 1920 or 2*pitch > 2048):
        raise ValueError('unsupported job or buffer geometry')
    p = RV()
    gold = []

    def fill(base, count, value):
        p.li(1, 4*base)
        p.li(2, value)
        def word():
            p.code.append(store(2, 1, 0))
            p.inc(1, 4)
            p.inc(2, 1)
        p.loop(count, 3, word)

    for j in range(jobs):
        base = j*pitch
        fill(base, a, 1+j*17)
        fill(base+a, b, 2+j)
        x = range(1+j*17, 1+j*17+a)
        y = range(2+j, 2+j+b)
        for i in range(c):
            if k=='add':
                value = x[i]+y[i]
            elif k=='mat16':
                value = sum(x[i//16*16+t]*y[16*t+i%16] for t in range(16))
            elif k=='fir':
                value = sum(x[i+t]*y[t] for t in range(4))
            else:
                value = sum(x[(i//32+t//3)*34+i%32+t%3]*y[t] for t in range(9))
            gold.append(value & 0xffff)

    def mark(value):
        p.li(30, value)
        p.code.append(store(30, 31, 0))

    def wait(reg, off):
        tag = f'poll{len(p.code)}'
        p.labels[tag] = len(p.code)
        p.code.append(load(9, reg, off))
        p.branch(9, 10, tag+'end')
        p.branch(0, 0, tag)
        p.labels[tag+'end'] = len(p.code)

    def copy(j, download=False):
        off = a+b if download else 0
        host = 4*(j*pitch+off)
        device = 8192+4*((j%2)*pitch+off)
        src, dst = (device, host) if download else (host, device)
        for i, value in enumerate((src, dst, c if download else a+b, 1)):
            p.li(25, value)
            p.code.append(store(25, 24, 4*i))
        wait(24, 12)

    def launch(j):
        p.li(11, 1+pitch*(j if mode=='uma' else j%2))
        p.code.append(store(11, 8, 0))

    def finish_job():
        if blocks:
            # Same verified scratch reduction on every launch in every mode.
            p.li(21, 0)
            def reduce():
                for i in range(16):
                    p.code.append(load(20, 19, i*4))
                    p.alu(21, 21, 20)
            p.loop(blocks, 23, reduce)
            tag = f'ok{len(p.code)}'
            p.branch(21, 22, tag)
            mark(4)
            p.labels[tag] = len(p.code)
        wait(8, 4)

    if blocks:
        fill(1920, 16, 1)
        p.li(19, 1920*4)
        p.li(22, 136*blocks)
    p.li(8, 0x4000)
    p.li(10, 2)
    p.li(24, 0x4010)
    p.li(31, MARK)
    mark(1)
    for j in range(jobs):
        if mode=='serial' or (mode=='overlap' and j==0):
            copy(j)
        launch(j)
        if mode=='overlap':
            if j:
                copy(j-1, True)
            if j+1 < jobs:
                copy(j+1)
        finish_job()
        if reuse > 1:
            def resident():
                launch(j)
                finish_job()
            p.loop(reuse-1, 27, resident)
        if mode=='serial' or (mode=='overlap' and j==jobs-1):
            copy(j, True)
    mark(2)
    for j in range(jobs):
        p.li(1, 4*(j*pitch+a+b))
        def read():
            p.code.append(load(6, 1, 0))
            p.inc(1, 4)
        p.loop(c, 4, read)
    mark(3)
    p.labels['stop'] = len(p.code)
    p.branch(0, 0, 'stop')
    return p.finish(), gold, pitch, a+b, c


def measure(k, n, jobs, reuse, blocks, mode):
    image, gold, pitch, inputs, outputs = program(k,n,jobs,reuse,blocks,mode)
    with TemporaryDirectory(dir=BUILD) as tmp:
        folder = Path(tmp)
        (folder/'cpu.hex').write_text(image)
        (folder/'gpu.hex').write_text(gpu(k,n))
        (folder/'gold.hex').write_text(''.join(f'{x:08x}\n' for x in gold))
        proc = subprocess.run([BUILD/f'm{int(mode!="uma")}/Vstream_tb',f'+J={jobs}',
            f'+P={pitch}',f'+I={inputs}',f'+O={outputs}',f'+R={reuse}'],
            cwd=tmp, capture_output=True, text=True, timeout=60)
        if proc.returncode:
            raise RuntimeError((k,n,jobs,reuse,blocks,mode,proc.stdout[-500:],proc.stderr))
        lines = proc.stdout.splitlines()
        data = next(l for l in lines if l.startswith('RESULT ')).split()[1:]
        row = dict(kernel=k,size=n,jobs=jobs,reuse=reuse,blocks=blocks,mode=mode)
        row.update(zip(FIELDS,map(int,data),strict=True))
        assert (row['device_words_during_gpu']>0) == (mode=='overlap' and jobs>1)
        edges = [tuple(map(int,l.split()[1:])) for l in lines if l.startswith('EDGE ')]
        return row, edges


def save(name, rows):
    with (OUT/name).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    rows, traces = [], []
    for k,n,jobs,work in [('add',64,4,1),('fir',64,4,3),('fir',128,4,6),
                          ('xcorr',64,4,6),('mat16',16,2,32)]:
        for blocks in (0,work):
            for count in range(1,jobs+1):
                for reuse in ((1,2,3) if count==1 else (1,2,4,8,16,32,64) if count==jobs else (1,)):
                    for mode in MODES:
                        row, edges = measure(k,n,count,reuse,blocks,mode)
                        rows.append(row)
                        if count==jobs and reuse==1 and not blocks:
                            traces.extend(dict(kernel=k,size=n,mode=mode,cycle=t,state=s)
                                          for t,s in edges)
    save('runs.csv',rows)
    save('edges.csv',traces)
    print(f'{len(rows)} checked batches')
