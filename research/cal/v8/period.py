"""Independent retrospective CAL v7 check. Run with Python 3 from the UMA repo
root, or pass the checkout path. Reads archived measurements only.
"""
import csv
import math
import statistics
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "results/cal"

def read(path):
    data = {}
    with (root / path).open() as src:
        for row in csv.DictReader(src):
            k = (row["kernel"], row["n"], row["jobs"], row["blocks"], row["pattern"],
                 row["gap"], row["pace"], int(row["reuse"]), int(row["mode"]))
            assert k not in data, k
            data[k] = int(row["cycles"]), int(row["total"])
    return data

def analyze(data, schedule, period):
    records = []
    costs = {qs: [] for qs in (tuple(range(3,9)),tuple(range(2,9)),(2,7,8))}
    for (*profile,r,m) in data:
        if m != 2 or profile[4] != schedule or r <= math.lcm(period,2)+2:
            continue
        def times(n, field=0):
            return [data[(*profile[:6], profile[6] if design == 2 else "0", n, design)][field]
                    for design in (0,1,2)]
        y = times(r)
        if period == 3 and r == 31:
            for counts, samples in costs.items():
                samples.append(sum(sum(times(q,1)) for q in counts)/sum(times(r,1)))
        for length in sorted({period,math.lcm(period,2)}):
            q = 3 + (r-3) % length
            prediction = [a + ((r-q)//length)*(b-c)
                          for a,b,c in zip(times(q),times(2+length),times(2))]
            pick = prediction.index(min(prediction))
            records.append((length,y[pick]-min(y),max(abs(a-b) for a,b in zip(y,prediction))))
    for length in sorted({period, math.lcm(period,2)}):
        rows = [(loss,err) for l,loss,err in records if l == length]
        assert len(rows) == {2:384,3:432}[period]
        print(schedule, "span",length,"misses",sum(loss>0 for loss,err in rows),
              "of",len(rows),"max error (cycles)",max(err for loss,err in rows))
    if period == 3:
        for counts, samples in costs.items():
            assert len(samples)==48
            print("R=31 median simulated-cycle ratio",counts,round(statistics.median(samples),4))

for policy, table in (("alternating",read("rtl/alternate.csv") | read("rtl/triple.csv")),
                      ("CPU priority",read("v5/priority.csv"))):
    print(policy)
    analyze(table, "alternate",2)
    analyze(table, "triple",3)
