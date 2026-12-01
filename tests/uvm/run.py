"""Compile the real SoC with XSim UVM 1.2 and run the system regression."""
import argparse
import random
import runpy
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "build" / "uvm"


def run(command, log):
    with (WORK / log).open("w") as output:
        result = subprocess.run(command, cwd=WORK, stdout=output, stderr=subprocess.STDOUT)
    report = (WORK / log).read_text(errors="replace")
    if result.returncode:
        raise SystemExit(f"{log} failed\n{report[-4000:]}")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", default="", help="Vivado bin directory (default: PATH)")
    parser.add_argument("--seed", type=int, default=1729)
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    def tool(name):
        path = shutil.which(str(Path(args.bin) / name) if args.bin else name)
        if not path:
            raise SystemExit(f"{name} not found. Set XSIM_BIN to your Vivado bin directory.")
        return path
    files = sorted((ROOT / "rtl").rglob("*.v")) + sorted((ROOT / "rtl").rglob("*.sv"))
    bench = ROOT / "tests" / "uvm"
    files += [bench / f for f in ("system_bus.sv", "system_tests.sv", "system_tb.sv")]
    run([tool("xvlog"), "--sv", "-L", "uvm", *files], "compile.log")
    run([tool("xelab"), "-L", "uvm", "--timescale", "1ns/1ps", "work.system_tb",
         "-s", "uma_uvm"], "elaborate.log")
    firmware = runpy.run_path(str(ROOT / "programs" / "build_demo.py"))["firmware"]
    rng = random.Random(args.seed)
    for kernel in ("add", "dot", "mul"):
        shutil.copyfile(ROOT / "programs" / f"gpu_{kernel}.hex", WORK / "gpu.hex")
        for variant in ("demo", f"seed_{args.seed}"):
            if variant == "demo":
                shutil.copyfile(ROOT / "programs" / f"cpu_{kernel}.hex", WORK / "cpu.hex")
            else:
                # Bounds keep the firmware's expected words within an ADDI immediate.
                # A forced zero and a signed operand exercise GPU width conversion.
                vectors = []
                for _ in range(2):
                    a = [rng.randrange(17) for _ in range(16)]
                    b = [rng.randrange(17) for _ in range(16)]
                    a[7] = 0
                    if kernel == "add":
                        a[0], b[0] = -5, rng.randrange(5, 17)
                    vectors.append((a, b))
                (WORK / "cpu.hex").write_text(firmware(kernel, vectors))
            log = run([tool("xsim"), "uma_uvm", "--testplusarg", f"KERNEL={kernel}", "-runall"],
                      f"{kernel}_{variant}.log")
            if not re.search(r"\[SYSTEM_PASS\] " + kernel + r":", log) or not all(
                re.search(rf"UVM_{severity}\s*:\s*0\b", log) for severity in ("ERROR", "FATAL")
            ):
                raise SystemExit(f"{kernel} {variant} failed\n{log[-4000:]}")
            print(variant, next(line for line in log.splitlines() if "[SYSTEM_PASS]" in line))

    # Check detection, including the failure ID. A timeout cannot pass this control.
    shutil.copyfile(ROOT / "programs" / "cpu_add.hex", WORK / "cpu.hex")
    shutil.copyfile(ROOT / "programs" / "gpu_dot.hex", WORK / "gpu.hex")
    log = run([tool("xsim"), "uma_uvm", "--testplusarg", "KERNEL=add", "-runall"],
              "negative_control.log")
    if not re.search(r"UVM_FATAL[^\n]*\[RESULT\]", log) or "[SYSTEM_PASS]" in log:
        raise SystemExit(f"Wrong-kernel control missed the arithmetic mismatch\n{log[-4000:]}")
    print("PASS negative control: scoreboard detected the wrong GPU kernel at its output store")


if __name__ == "__main__":
    main()
