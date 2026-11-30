"""Generate RV32 firmware for the three fixed GPU instruction ROMs."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PASS_ADDR = 0x100


def addi(rd, rs, value):
    assert -2048 <= value < 2048
    return ((value & 0xfff) << 20) | rs << 15 | rd << 7 | 0x13


def load(rd, base, offset):
    return offset << 20 | base << 15 | 2 << 12 | rd << 7 | 0x03


def store(src, base, offset):
    return (offset >> 5) << 25 | src << 20 | base << 15 | 2 << 12 | (offset & 31) << 7 | 0x23


def beq(a, b, offset):
    assert offset % 2 == 0 and -4096 <= offset < 4096
    return (((offset >> 12) & 1) << 31 | ((offset >> 5) & 63) << 25 |
            b << 20 | a << 15 | ((offset >> 1) & 15) << 8 |
            ((offset >> 11) & 1) << 7 | 0x63)


def firmware(kernel, vectors=None):
    code = []
    labels = {}
    branches = []

    def branch(a, b, target):
        branches.append((len(code), a, b, target))
        code.append(0)

    # x8 holds GPU_START. x1 and x2 are the START command and DONE status.
    code.extend([addi(1, 0, 1), addi(2, 0, 2), addi(8, 0, 1024)])
    for _ in range(4):
        code.append(8 << 20 | 8 << 15 | 8 << 7 | 0x33)  # add x8,x8,x8
    for run in (1, 2):
        a = [run * 10 + i for i in range(16)]
        b = [run + i % 5 for i in range(16)]
        if vectors is not None:
            a, b = vectors[run - 1]
        elif kernel == 'add':
            a[0] = -1  # CPU stores 0xffffffff; GPU add wraps at 16 bits.
        if kernel == 'add':
            expected = [(x + y) & 0xffff for x, y in zip(a, b)]
        elif kernel == 'dot':
            expected = [x * y for x, y in zip(a, b)]
        else:
            expected = [sum(a[4*r+k] * b[4*k+c] for k in range(4))
                        for r in range(4) for c in range(4)]
        # Ordinary CPU SW instructions initialize A, B, and poison the output.
        for word, value in enumerate(a + b + [-2] * 16):
            code.extend([addi(3, 0, value), store(3, 0, 4 * word)])
        code.append(store(1, 8, 0))
        labels[f'poll{run}'] = len(code)
        code.extend([load(4, 0, 0), load(4, 8, 4)])  # shared SRAM access during GPU work
        branch(4, 2, f'check{run}')
        branch(0, 0, f'poll{run}')
        labels[f'check{run}'] = len(code)
        for i, value in enumerate(expected):
            code.extend([addi(5, 0, value), load(4, 0, 128 + 4*i)])
            branch(4, 5, f'ok{run}_{i}')
            branch(0, 0, 'fail')
            labels[f'ok{run}_{i}'] = len(code)
    code.append(store(1, 0, PASS_ADDR))
    labels['stop'] = len(code)
    branch(0, 0, 'stop')
    labels['fail'] = len(code)
    code.append(store(0, 0, PASS_ADDR))
    branch(0, 0, 'fail')
    for pc, a, b, target in branches:
        code[pc] = beq(a, b, (labels[target] - pc) * 4)
    assert len(code) < 1024
    return '@0\n' + ''.join(f'{w:08x}\n' for w in code)


if __name__ == '__main__':
    for kernel in ('add', 'dot', 'mul'):
        (ROOT / f'cpu_{kernel}.hex').write_text(firmware(kernel))
