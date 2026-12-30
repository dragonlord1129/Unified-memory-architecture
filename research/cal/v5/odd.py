"""Prospective odd-pair test. Freeze and publish before running any target."""
import csv
import hashlib
import importlib.util
import json
import sys
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run
from workload import ROOT

# Load a private copy of the frozen firmware generator, leaving all old kernels unchanged.
spec = importlib.util.spec_from_file_location("flux_firmware", HERE.parent/"workload.py")
firmware = importlib.util.module_from_spec(spec)
spec.loader.exec_module(firmware)
OUT = ROOT/"results/cal/v5/odd"
TARGETS = (5, 8, 11, 16, 23, 32, 40)
PROFILES = list(product(("flux",), (80, 128, 160), (2, 6, 10),
                        ("stride", "burst43", "burst109"), (0, 2, 4), (0, 5)))
METHODS = {"adjacent": (2,3), "odd": (1,3), "odd_exact": (1,2,3),
           "ols": (1,2,3), "i3": (3,), "i23": (2,3)}
FIELDS = "kernel n blocks pattern gap pace R method G P D pick".split()


def shape(k, n):
    assert k == "flux" and n in (80,128,160)
    return 2*n


def reference(k, x, w):
    """Circular, variable-coefficient centered difference on 16 interleaved signals."""
    return [(a + 2*w[i]*(x[(i+16)%len(x)]-x[i-16]) + w[i]) % 65536
            for i,a in enumerate(x)]


def kernel(k, n):
    rom = {}
    pc = 256
    def op(code, d=0, a=0, b=0, imm=0):
        nonlocal pc
        rom[pc] = (code<<28)|(d<<24)|(a<<20)|(b<<16)|imm
        pc += 1
    for warp in range(4):
        rom[64*warp] = 0x90000000|pc
        for i in range(warp*16,n,64):
            for reg, address in enumerate((i,(i+16)%n,(i-16)%n,n+i),1):
                op(6,reg,15,imm=address)
            op(1,5,2,3)  # right minus left
            op(5,6,5,4)
            op(0,7,6,6)
            op(0,8,7,1)
            op(0,9,8,4)
            op(7,0,15,9,2*n+i)
        op(10)
    return ''.join(f'@{a:04x} {v:08x}\n' for a,v in sorted(rom.items()))


firmware.shape, firmware.reference, firmware.kernel = shape, reference, kernel
run.program = firmware.program


def cases(counts, profiles=PROFILES):
    return sorted({(k,n,4,r,b,s,m,g,d if m==2 else 0)
                   for k,n,b,s,g,d in profiles for r in counts for m in range(3)})


def read(path):
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    data = {(x["kernel"],int(x["n"]),int(x["blocks"]),x["pattern"],int(x["gap"]),
             int(x["pace"]),int(x["reuse"]),int(x["mode"])):
            (int(x["cycles"]),int(x["period"]),int(x["total"])) for x in rows}
    assert len(data)==len(rows)
    return data


def get(data, p, r, m):
    return data[(*p[:-1],p[-1] if m==2 else 0,r,m)]


def predict(data, p, r, m, method):
    def t(i):
        return get(data,p,i,m)[0]
    q = 2 + r%2
    if method=="adjacent":
        return t(3)+(r-3)*(t(3)-t(2))
    if method=="odd":
        return t(3)+(r-3)*(t(3)-t(1))/2
    if method=="odd_exact":
        return t(q)+(r-q)*(t(3)-t(1))/2
    if method=="ols":
        return (t(1)+t(2)+t(3))/3+(r-2)*(t(3)-t(1))/2
    assert method in ("i3","i23")
    base = 3 if method=="i3" else q
    return t(base)+(r-base)*get(data,p,3,m)[1]


def forecasts(data, profiles=PROFILES, methods=METHODS):
    for p,r,method in product(profiles,TARGETS,methods):
        y = [predict(data,p,r,m,method) for m in range(3)]
        yield [*p,r,method,*y,y.index(min(y))]


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def signature():
    sources = [HERE/"odd.py",HERE.parent/"workload.py",HERE.parent/"run.py",
               HERE.parent/"cal_tb.sv", ROOT/"research/firmware.py",
               OUT/"calibration.csv",OUT/"forecasts.csv"]
    return {str(f.relative_to(ROOT)):digest(f) for f in sources}


def verify():
    assert __debug__ and json.loads((OUT/"freeze.json").read_text())==signature()
    cal = read(OUT/"calibration.csv")
    expected = [FIELDS]+[list(map(str,a)) for a in forecasts(cal)]
    with (OUT/"forecasts.csv").open() as f:
        assert list(csv.reader(f))==expected
    print(len(expected)-1,"frozen predictions verified",digest(OUT/"freeze.json"))


if __name__=="__main__":
    if not __debug__:
        raise ValueError("Enable assertions")
    stage = sys.argv[1]
    if stage=="freeze":
        OUT.mkdir(exist_ok=False,parents=True)
        run.sweep(cases([1,2,3]),OUT/"calibration.csv")
        with (OUT/"forecasts.csv").open("x",newline="") as f:
            writer=csv.writer(f,lineterminator="\n")
            writer.writerow(FIELDS)
            writer.writerows(forecasts(read(OUT/"calibration.csv")))
        (OUT/"freeze.json").write_text(json.dumps(signature(),indent=2)+"\n")
        verify()
    elif stage=="target":
        verify()
        if (OUT/"targets.csv").exists():
            raise FileExistsError("Use a fresh extract to rerun the targets")
        run.sweep(cases(TARGETS),OUT/"targets.csv")
    elif stage=="audit":
        verify()
    else:
        raise ValueError(stage)
