"""Figures use cycles, clock-edge events and fractions from simulated RTL."""
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

INK = "#20394c"
TEAL = "#087d75"
BLUE = "#396fa0"
ORANGE = "#ab531d"
DEMOS = {"add": "Vector addition", "dot": "Element-wise product", "mul": "4 × 4 matrix multiply"}
STATES = ["Idle", "Select warp", "Check request", "Select line", "Await grant",
          "Capture response", "Complete", "Pack store"]


def save(fig, out, name):
    for ext in ("png", "pdf"):
        fig.savefig(out / f"{name}.{ext}", dpi=175, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw(out, rows, traces):
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.labelcolor": INK,
                         "text.color": INK, "pdf.fonttype": 42})
    index = {(r["kernel"], int(r["size"]), r["mode"]): int(r["cycles"]) for r in rows}
    cases = [("mat16", 16, "16 × 16 matrix"), ("fir", 512, "4-tap FIR"),
             ("xcorr", 512, "3 × 3 cross-correlation"), ("stride", 512, "Strided update")]
    fig, axs = plt.subplots(2, 2, figsize=(9, 5.8), layout="constrained")
    for ax, (kernel, size, label) in zip(axs.flat, cases):
        vals = [index[kernel, size, m] for m in ("scalar", "split", "uma")]
        ax.barh([2, 1, 0], vals, color=[BLUE, ORANGE, TEAL], height=.57)
        ax.set_yticks([2, 1, 0], ["CPU only", "GPU + CPU copies", "GPU + shared SRAM"])
        ax.set_title(label, loc="left", fontweight="bold")
        ax.set_xlim(0, 123000)
        ax.set_xticks([0, 50000, 100000], ["0", "50k", "100k"])
        for y, v in zip([2, 1, 0], vals):
            ax.text(v+1800, y, f"{v:,}", va="center", fontsize=9)
        ax.set_xlabel("Host-visible cycles")
    fig.suptitle("Time until the CPU can use the result", fontsize=17, fontweight="bold")
    save(fig, out, "system-cycles")

    fig, axes = plt.subplots(1, 3, figsize=(11, 4), sharey=True, layout="constrained")
    uma = {r["kernel"]: r for r in rows if r["mode"] == "uma"}
    metrics = [
        ("Active lane slots", "Active slots / (16 × busy cycles)", "active_lanes", "busy_cycles", 16, TEAL),
        ("Store-line fill", "Written words / (16 × stores)", "store_words", "store_lines", 16, BLUE),
        ("GPU line wait", "Waiting cycles / busy cycles", "gpu_wait", "busy_cycles", 1, ORANGE),
    ]
    for ax, (title, caption, numerator, denominator, factor, color) in zip(axes, metrics):
        for y, (kernel, _, _) in enumerate(cases):
            row = uma[kernel]
            pct = 100 * int(row[numerator]) / (factor * int(row[denominator]))
            ax.barh(y, pct, color=color, height=.52)
            ax.text(pct+2, y, f"{pct:.1f}%", va="center", fontsize=9)
        ax.set_xlim(0, 123)
        ax.set_xticks([0, 50, 100], ["0%", "50%", "100%"])
        ax.set_yticks(range(4), [c[2] for c in cases])
        ax.set_title(title, fontweight="bold")
        ax.set_xlabel(caption, fontsize=9)
    axes[0].invert_yaxis()
    fig.suptitle("How the GPU uses its lanes and shared port", fontsize=16, fontweight="bold")
    save(fig, out, "kernel-activity")

    r = [r for r in traces["add"] if r["job"] == 1]
    fields = [("cpu_hold","CPU pipeline held"),("cpu_status_read","CPU status read"),
              ("issue","Warp instruction issue"),("alu_wb","ALU writeback enable"),
              ("load_wb","Load writeback enable"),("mem_enqueue","Warp memory request"),
              ("cpu_ram_grant","SRAM accepts CPU word"),("line_read","SRAM accepts GPU read"),
              ("line_write","SRAM accepts GPU store"),("line_wait","GPU waits for grant")]
    fig, ax = plt.subplots(figsize=(10, 4.7), layout="constrained")
    for y,(key,label) in enumerate(fields):
        ax.axhspan(y-.46,y+.46,color="#edf2f4", zorder=0)
        ax.broken_barh([(i-.5,1) for i, v in enumerate(r) if v[key]], (y-.34,.68),
                       facecolors=BLUE if key.startswith("cpu") else TEAL)
    ax.set_yticks(range(len(fields)),[p[1] for p in fields])
    ax.set_ylim(len(fields)-.5,-.5)
    ax.set_xlim(-.5,len(r)-.5)
    ax.set_title("One vector addition, clock by clock", fontweight="bold", loc="left")
    ax.set_xlabel("Cycle from first busy edge   •   colored cell = signal asserted")
    save(fig, out, "addition-timeline")

    # One row per job; categories may overlap within a cycle.
    summary = []
    for name, trace in traces.items():
        for launch in (1,2):
            job = [r for r in trace if r["job"]==launch]
            data = {"demo":name,"launch":launch,"busy_cycles":len(job)}
            for key, _ in fields:
                data[key] = sum(r[key] for r in job)
            for i in range(4):
                data[f"warp_{i}_issues"] = sum(r["issue"] for r in job if r["warp"]==i)
            for i,state in enumerate(STATES):
                data[state] = sum(r["mem_state"]==i for r in job)
            summary.append(data)
    with (out / "module-counts.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=summary[0].keys())
        writer.writeheader()
        writer.writerows(summary)
    first = [r for r in summary if r["launch"]==1]
    fig, axs = plt.subplots(1,2,figsize=(10,4.6),layout="constrained",
                           gridspec_kw={"width_ratios":[1,1.25]})
    labels = ["Add","Product","Matrix"]
    for ax, keys, names, colors, title in [
        (axs[0],[f"warp_{i}_issues" for i in range(4)], [f"Warp {i}" for i in range(4)],
         [TEAL,BLUE,ORANGE,"#85609c"],"Instructions issued by warp"),
        (axs[1],STATES,STATES,["#c9d6df","#507191","#42a4a5","#086f69","#be702c",
          "#955784","#5a576c","#d5a82e"],"Memory scheduler time by state")]:
        totals=np.zeros(len(first))
        for key, name, color in zip(keys,names,colors):
            vals=np.array([r[key] for r in first],dtype=float)
            if ax is axs[1]:
                vals=100*vals/np.array([r["busy_cycles"] for r in first])
            ax.bar(labels,vals,bottom=totals,label=name,color=color,width=.62)
            totals+=vals
        ax.set_title(title,fontsize=12,fontweight="bold")
        ax.legend(loc="upper center",bbox_to_anchor=(.5,-.1),ncol=2,frameon=False,fontsize=9)
        ax.set_ylabel("Instructions (excluding halt)" if ax is axs[0] else "Share of GPU busy cycles (%)")
    fig.suptitle("Scheduler activity during the first launch",fontweight="bold",fontsize=15)
    save(fig,out,"scheduler-activity")
