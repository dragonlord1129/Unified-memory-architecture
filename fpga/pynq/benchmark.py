"""Notebook helper for an already loaded UMA AXI peripheral."""
from time import monotonic


def run_fir(ip, timeout=2.0):
    """Run the fixed four-job ROM and verify every full-width CPU result."""
    if ip.read(0x24) != 0x554D4101:
        raise ValueError("Unexpected UMA peripheral ID")
    if ip.read(4) & 1:
        raise RuntimeError("Benchmark already running")
    ip.write(0, 1)
    deadline = monotonic() + timeout
    while True:
        status = ip.read(4)
        if status & 4:
            raise RuntimeError(f"Hardware fault, status={status:#x}, total={ip.read(32)}")
        if status & 2:
            break
        if monotonic() >= deadline:
            raise TimeoutError("No completion. Write 2 to offset 0 to abort.")
    names = ('cycles', 'gpu_cycles', 'dma_cycles', 'overlap_cycles',
             'dma_words', 'count', 'total')
    stats = {key: ip.read(8 + 4*i) for i, key in enumerate(names)}
    if stats['count'] != 512:
        raise ValueError(f"Unexpected readback count {stats['count']}")
    samples = [ip.read(0x800 + 4*i) for i in range(512)]
    for index, actual in enumerate(samples):
        job, i = divmod(index, 128)
        expected = sum((1 + 17*job + i + k)*(2 + job + k) for k in range(4)) & 0xffff
        if actual != expected:
            raise ValueError(f"Job {job}, sample {i}: got {actual}, expected {expected}")
    return stats, samples
