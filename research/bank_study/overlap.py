"""Optimistic repeated independent jobs, one bidirectional DMA and one GPU."""
def bounds(row, jobs=16):
    h, d, g = (int(row[k]) for k in ('dma_h2d', 'dma_d2h', 'busy_cycles'))
    measured = int(row['cycles'])
    assert h+d == int(row['dma_busy']) and h+d+g <= measured and jobs >= 1
    # Neither resource can issue two jobs at once. First input and last
    # output cannot overlap compute. Ignore software and bank contention.
    return dict(serial_cycles=measured, ideal_interval_floor=max(h+d, g),
                jobs=jobs, batch_floor=max(jobs*(h+d), h+jobs*g+d, h+g+d),
                serial_batch=jobs*measured)
