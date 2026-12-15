"""Run RTL checks, capture module activity, and produce reproducible figures."""
import argparse
import csv
from pathlib import Path
import subprocess
import sys

from plots import draw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUILD = ROOT / "build/python-activity"
DEFAULT_OUTPUT = HERE / "results"
DEMOS = ("add", "dot", "mul")
UNITS = ("cpu_stall", "coalescer", "shared_sram")


def logged(args, log):
    with log.open("w") as out:
        result = subprocess.run(args, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f"{log.name}: {log.read_text()[-2000:]}")
    return log.read_text()


def simulate(name, output):
    is_demo = name in DEMOS
    top = "soc_tb" if is_demo else name + "_tb"
    executable = BUILD / ("probe_" + name)
    rtl = sorted(p for p in (ROOT / "rtl").rglob("*") if p.suffix in (".v", ".sv"))
    args = ["iverilog", "-g2012", "-s", top]
    if is_demo:
        args += ["-s", "activity_monitor", HERE / "activity_monitor.sv"]
        for field in ("CPU", "GPU"):
            args += [f'-Psoc_tb.{field}_IMAGE="programs/{field.lower()}_{name}.hex"']
    logged(args + ["-o", executable, *rtl, ROOT / "tests" / (top + ".sv")],
           BUILD / (name + "-compile.log"))
    trace = output / (name + "-trace.csv")
    log = logged(["vvp", executable, "+TRACE=" + str(trace)], BUILD / (name + ".log"))
    message = next((line for line in log.splitlines() if line.startswith("PASS")), None)
    if not message:
        raise RuntimeError(f"Missing completion signature for {name}")
    print(message)
    return message


def read_trace(path):
    with path.open() as f:
        rows = [{k: int(v) for k, v in row.items()} for row in csv.DictReader(f)]
    if {r["job"] for r in rows} != {1, 2}:
        raise ValueError(f"Expected two jobs in {path}")
    for job in (1, 2):
        block = [r for r in rows if r["job"] == job]
        if [r["tick"] for r in block] != list(range(len(block))):
            raise ValueError(f"Missing busy cycles in {path}")
        if not any(r["line_write"] for r in block):
            raise ValueError(f"Missing GPU stores in {path}")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycles", type=Path, help="Reuse a completed research/bench.py CSV")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)
    checks = [simulate(name, output) for name in (*UNITS, *DEMOS)]
    traces = {name: read_trace(output / (name + "-trace.csv")) for name in DEMOS}
    source = args.cycles or BUILD / "cycles.csv"
    if not args.cycles:
        logged([sys.executable, ROOT / "research/bench.py", "--build", BUILD,
                "--results", source], BUILD / "bench.log")
    with source.open() as f:
        rows = list(csv.DictReader(f))
    with (ROOT / "research/results/cycles.csv").open() as f:
        archived = list(csv.DictReader(f))
    key = lambda r: (r["kernel"], r["size"], r["mode"])
    if sorted(map(key, rows)) != sorted(map(key, archived)):
        raise ValueError("Incomplete benchmark matrix")
    matches = sorted(rows, key=key) == sorted(archived, key=key)
    draw(output, rows, traces)
    (output / "cycles.csv").write_bytes(source.read_bytes())
    words = sum(int(r["checked"]) for r in rows)
    (output / "checks.txt").write_text("\n".join(checks + [
        f"{len(rows)} benchmark runs; {words} checked words.",
        f"All counters match archived results: {matches}"]) + "\n")
    print((output / "checks.txt").read_text())


if __name__ == "__main__":
    main()
