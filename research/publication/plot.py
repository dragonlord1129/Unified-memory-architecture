"""Build two-column manuscript figures from the archived measurements."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator, FuncFormatter

OUT = Path(__file__).resolve().parent
DATA = OUT.parent / "results"
with (DATA / "cycles.csv").open() as stream:
    rows = {(r["kernel"], int(r["size"]), r["mode"]): r for r in csv.DictReader(stream)}
work = [("mat16", 16), ("fir", 512), ("xcorr", 512), ("stride", 512)]
labels = ["Matmul", "FIR", "Xcorr", "Stride"]
modes = ["scalar", "split", "uma"]
names = ["Scalar CPU", "Split + CPU copy", "Shared SRAM"]
colors = ["#555555", "#b45212", "#007288"]
markers = ["s", "^", "o"]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8.5, "axes.labelsize": 8.5,
                     "axes.titlesize": 9, "axes.titleweight": "bold", "axes.spines.top": False,
                     "axes.spines.right": False, "axes.axisbelow": True, "pdf.fonttype": 42,
                     "svg.fonttype": "none", "legend.frameon": False, "lines.linewidth": 1.5})


def value(k, n, mode, field="cycles"):
    return int(rows[k, n, mode][field])


def save(fig, name):
    for ext in ("pdf", "svg", "png"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=320, facecolor="white")
    svg = OUT / f"{name}.svg"
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text().splitlines()) + "\n")
    plt.close(fig)


def panels(height=3.05):
    return plt.subplots(1, 2, figsize=(7.16, height), layout="constrained")


def draw_cycles(ax, sizes, mode_ids):
    for i in mode_ids:
        ax.plot(sizes, [value("add", n, modes[i]) for n in sizes], marker=markers[i],
                ms=3.6, color=colors[i], label=names[i])
    ax.set_xlabel("Logical vector length (elements)")
    ax.set_ylabel("Host-visible cycles")
    ax.grid(axis="y", alpha=.20)


def performance():
    fig, (a, b) = panels()
    x = np.arange(len(work))
    for i, shift in [(0, -.1), (1, .1)]:
        gains = [value(k,n,modes[i]) / value(k,n,"uma") for k,n in work]
        a.scatter(x+shift, gains, marker=markers[i], color=colors[i], label=names[i], s=27)
    a.axhline(1, color="#555", ls=":", lw=1)
    a.set(xticks=x, xticklabels=labels, ylim=(0,31), ylabel="Baseline cycles / UMA cycles")
    a.set_title("(a)  End-to-end speedup", loc="left")
    a.grid(axis="y", alpha=.2)
    a.legend(fontsize=7.6, loc="upper left")
    for kidx,(k,n) in enumerate(work):
        for i,m in enumerate(["split","uma"]):
            total=value(k,n,m)
            busy=value(k,n,m,"busy_cycles")
            pos=kidx+(i-.5)*.35
            b.bar(pos,busy/1000,.30,color=colors[i+1])
            b.bar(pos,(total-busy)/1000,.30,bottom=busy/1000,facecolor="white",
                  edgecolor=colors[i+1],linewidth=.8,hatch="////")
    b.set(xticks=x,xticklabels=labels,ylabel="Host-visible cycles (thousands)",ylim=(0,34))
    b.set_title("(b)  Split (left) and UMA (right)",loc="left")
    b.grid(axis="y", alpha=.2)
    from matplotlib.patches import Patch
    b.legend(handles=[Patch(color="#555",label="GPU busy"),Patch(facecolor="white",edgecolor="#555",
             hatch="////",label="GPU idle")],loc="upper left",fontsize=7.5)
    save(fig,"fig1-kernels")


def scaling():
    fig,(a,b)=panels()
    sizes=sorted(n for k,n,m in rows if k=="add" and m=="uma")
    draw_cycles(a,sizes,range(3))
    a.set_xscale("log",base=2)
    a.set_yscale("log")
    a.set_xticks([1,4,16,64,256,512],["1","4","16","64","256","512"])
    a.set_title("(a)  Full size sweep (log axes)",loc="left")
    a.legend(fontsize=7.5)
    draw_cycles(b,[n for n in sizes if n<=8],[0,2])
    b.set(xticks=range(1,9),ylim=(0,160))
    b.axvline(4,ls=":",color="#666",lw=1)
    b.annotate("First UMA win",xy=(4,61),xytext=(4.25,28),fontsize=8,
               arrowprops={"arrowstyle":"->","lw":.8})
    b.set_title("(b)  Launch crossover (linear axes)",loc="left")
    save(fig,"fig2-scaling")


def footprint():
    fig,(a,b)=panels()
    config=[DATA / ("k24_"+m) for m in modes]
    x=np.arange(3)
    for i,(folder,c) in enumerate(zip(config,colors)):
        lines=(folder/"area.rpt").read_text().splitlines()
        percentages=[]
        for term in ["CLB LUTs","CLB Registers","Block RAM Tile"]:
            fields=next(line.strip().strip("|").split("|") for line in lines
                        if line.startswith("|") and line.split("|")[1].strip()==term)
            percentages.append(float(fields[-1]))
        a.bar(x+(i-1)*.24,percentages,.22,color=c,hatch=["..","//",""][i],label=names[i])
        with (folder/"clock_sweep.csv").open() as stream:
            tests=list(csv.DictReader(stream))
        passed=[int(r["mhz"]) for r in tests if min(float(r["setup_ns"]),float(r["hold_ns"]))>=0]
        failed=[int(r["mhz"]) for r in tests if min(float(r["setup_ns"]),float(r["hold_ns"]))<0]
        lo,hi=max(passed),min(failed)
        assert hi==lo+1
        b.plot([lo,hi],[i,i],c=c,lw=1)
        b.scatter(lo,i,c=c,s=32)
        b.scatter(hi,i,facecolor="white",edgecolor=c,s=32)
        b.text(hi+1.8,i,f"{lo} / {hi}",va="center",fontsize=8)
    a.set(xticks=x,xticklabels=["LUT","Register","BRAM"],ylabel="Share of K24 capacity (%)",ylim=(0,19))
    a.set_title("(a)  Routed resource utilization",loc="left")
    a.legend(fontsize=7.4);a.grid(axis="y",alpha=.2)
    b.set(yticks=x,yticklabels=["CPU","Split","UMA"],ylim=(2.6,-.6),xlim=(144,195),xlabel="Internal clock (MHz)")
    b.set_title("(b)  Last pass / first fail",loc="left");b.grid(axis="x",alpha=.2)
    save(fig,"fig3-k24")


def published():
    fig,ax=plt.subplots(figsize=(7.16,2.35),layout="constrained")
    xc7=next(int(l.split("|")[2]) for l in (DATA/"xc7/area.rpt").read_text().splitlines()
             if l.startswith("|") and l.split("|")[1].strip().rstrip("*")=="Slice LUTs")
    # Published configurations and exact table references appear in README.md.
    for i,(v,lab) in enumerate([(xc7,f"{xc7:,}"),(30000,"≈30,000"),(132397,"132,397")]):
        ax.barh(i,v,color=colors[2] if i==0 else "#84919a",height=.47)
        ax.text(v+2000,i,lab,va="center")
    ax.set(yticks=range(3),yticklabels=["UMA SoC · XC7Z020","FGPU · 1 CU · XC7Z045","Vortex · 4 cores · XCV80"],
           ylim=(2.65,-.65),xlim=(0,160000),xlabel="Reported FPGA LUT count")
    ax.xaxis.set_major_locator(FixedLocator([0,40000,80000,120000,160000]))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,_: f"{int(x):,}"))
    ax.grid(axis="x",alpha=.2)
    save(fig,"fig4-published")


if __name__=="__main__":
    performance()
    scaling()
    footprint()
    published()
