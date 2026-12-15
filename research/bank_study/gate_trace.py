"""Check sampled checkpoint nets. Sample before value updates at each rising clock."""
import argparse
from pathlib import Path

def check_trace(vcd, gold):
    signals={}
    values={}
    phase=count=edge=0
    was_x6=busy_seen=False
    start=None
    def number(name,bits=None):
        raw=values.get(name,'x')
        if bits:raw=raw[-bits:]
        return None if set(raw)&set('xzXZ') else int(raw,2)
    def sample():
        nonlocal phase,count,edge,was_x6,busy_seen,start
        edge+=1
        if number('busy')==1:busy_seen=True
        if number('ram_rsp')==1 and number('cpu_write')==1 and number('cpu_addr')==0x7fc:
            mark=number('cpu_wdata',16)
            if mark!=phase+1:raise ValueError(f'Unexpected marker {mark} at clock {edge}')
            phase=mark
            if mark==1:start=edge
            if mark==2:
                if edge-start!=60 or not busy_seen or number('done')!=1 or number('fault')!=0:
                    raise ValueError(f'Bad completion at clock {edge}, start {start}')
            if mark==3 and (count!=16 or number('fault')!=0):raise ValueError('Incomplete readback')
        x6=number('RD_W')==6
        if phase==2 and x6 and not was_x6:
            if count>=16 or number('ResultW')!=gold[count]:
                raise ValueError(f'Wrong routed result at word {count}')
            count+=1
        was_x6=x6
    changes={}
    def commit():
        if changes.get('clk_IBUF_BUFG')=='1' and values.get('clk_IBUF_BUFG')=='0':sample()
        values.update(changes);changes.clear()
    for line in vcd.read_text().splitlines():
        if line.startswith('$var'):
            fields=line.split();signals[fields[3]]=fields[4]
        elif line.startswith('#'):commit()
        elif line.startswith('b'):
            value,key=line.split();changes[signals[key]]=value[1:]
        elif line[:1] in ('0','1','z','x'):changes[signals[line[1:]]]=line[0]
    commit()
    if phase!=3:raise ValueError(f'Last marker was {phase}, checked {count}, busy seen {busy_seen}')
    print('GATE_TRACE_PASS 16 oracle results, observed busy/done/fault and 60 marker-to-marker clocks')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('vcd',type=Path);ap.add_argument('gold',type=Path)
    args=ap.parse_args()
    check_trace(args.vcd,[int(s,16) for s in args.gold.read_text().splitlines()])
