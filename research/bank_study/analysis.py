"""Regenerate figures and numerical comparisons from checked simulation CSVs."""
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE=Path(__file__).resolve().parent
R=HERE/'results'; OUT=HERE/'figures'; OUT.mkdir(exist_ok=True)
data=pd.read_csv(R/'full.csv')
names={'scalar':'Scalar CPU','split':'CPU copies','dma':'Word DMA','uma':'Global UMA','conservative':'Bank-aware stores','precise':'Bank-aware reads + stores'}
colors=dict(zip(names,['#556578','#ce8036','#86529a','#427aaf','#93a43c','#087c71']))
cases=['mat16','fir','xcorr','stride']
plt.rcParams.update({'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'font.size':10})

def export(fig,name):
    for ext in ('svg','pdf','png'):fig.savefig(OUT/(name+'.'+ext),dpi=220,bbox_inches='tight')
    plt.close(fig)

def curve(ax,df,x,y,modes):
    for mode in modes:
        d=df[df['mode']==mode].sort_values(x)
        ax.plot(d[x],d[y],marker='o',ms=3,label=names[mode],color=colors[mode])
    ax.grid(axis='y',alpha=.2)

clean=data.query("policy=='status' and reuse==1 and bank==0 and offset==0")
bench=clean.pivot(index=['kernel','size'],columns='mode',values='cycles')
bench.to_csv(R/'matched.csv')
main=bench.loc[[(k,16 if k=='mat16' else 512) for k in cases]].copy()
fig,ax=plt.subplots(figsize=(9,4.5),layout='constrained')
main.index=['Matrix 16 × 16','4-tap FIR','3 × 3 cross-correlation','Stride 2']
main[list(names)].rename(columns=names).plot.bar(ax=ax,color=list(colors.values()),rot=0)
ax.set_ylabel('Host-visible cycles (log scale)');ax.set_yscale('log')
ax.set_title('Clean polling gives all three UMA variants the same cycle count')
ax.legend(ncol=3,fontsize=8);export(fig,'matched')
one=data.query("reuse==1 and traffic==1 and bank==0 and offset==0")
fig,axes=plt.subplots(2,2,figsize=(11,7),layout='constrained')
mat=one.query("kernel=='mat16' and mode in ['uma','precise'] and policy in ['status','control','legacy']")
for ax,metric,title in zip(axes[0],['cycles','busy_cycles'],['Input-ready to output-ready','GPU busy interval']):
    tab=mat.pivot(index='policy',columns='mode',values=metric).loc[['legacy','control','status']]
    tab.rename(columns=names).plot.bar(ax=ax,rot=0,color=[colors[m] for m in tab.columns])
    ax.set(ylabel='Cycles',xlabel='Completion loop',title=title);ax.legend(fontsize=8)
read=data.query("kernel=='mat16' and policy=='read' and bank==0 and offset==0")
read=read.assign(actual=read.host_grants/read.busy_cycles)
curve(axes[1,0],read,'traffic','cycles',['uma','precise','dma'])
axes[1,0].set(xlabel='Host reads between status polls',ylabel='Host-visible cycles',title='Instruction pacing changes contention');axes[1,0].legend(fontsize=8)
for m in ('uma','precise'):
    d=read[read['mode']==m];axes[1,1].scatter(d.actual,100*d.overlap_conflicts/d.both_valid,label=names[m],color=colors[m])
axes[1,1].set(xlabel='Accepted CPU data words / GPU busy cycle',ylabel='Overlapping cycles with a bank conflict (%)',title='Measured host traffic and demand overlap');axes[1,1].legend(fontsize=8)
export(fig,'polling-contention')

fig,axes=plt.subplots(2,2,figsize=(11,7),layout='constrained')
for k,ax in zip(cases,axes.flat):
    d=data.query("kernel==@k and policy=='read' and traffic==1 and bank==0")
    curve(ax,d,'offset','cycles',['uma','precise'])
    ax.set(xlabel='Input buffer offset (words)',ylabel='Host-visible cycles',title=k)
axes.flat[0].legend(fontsize=8);export(fig,'alignment')
fig,axes=plt.subplots(1,2,figsize=(10,4),layout='constrained')
stride=clean[clean.kernel.str.startswith('stride_')].copy()
stride['step']=stride.kernel.str.split('_').str[-1].astype(int)
stride['density']=100*stride.store_words/(16*stride.store_lines)
curve(axes[0],stride,'step','density',['precise']);axes[0].set(xlabel='Stride (words)',ylabel='Enabled store words (%)',title='32 useful updates')
curve(axes[1],clean.query("kernel=='add' and size<=33"),'size','cycles',['scalar','uma','dma','split'])
axes[1].set(xlabel='Logical elements',ylabel='Cycles',title='Small vector crossover');axes[1].legend(fontsize=8)
export(fig,'stride-size')

res=pd.read_csv(R/'residency.csv')
fig,axes=plt.subplots(2,2,figsize=(10,7),layout='constrained')
for scenario,ax in zip(('final','visible','partial','fresh'),axes.flat):
    d=res.query('scenario==@scenario and seed==17').copy();d['mean']=d.cycles/d.launches
    curve(ax,d,'launches','mean',['split','dma','precise'])
    ax.set(xlabel='Launches',ylabel='Cycles per result vector',title=scenario)
axes.flat[0].legend(fontsize=8);export(fig,'residency')

# Calibration uses two sizes only. The target's measured compute time is an
# input to the transfer model; residuals test the transfer/control estimate.
model=[]
for m in ('split','dma'):
    def overhead(n):return bench.loc[('add',n),m]-bench.loc[('add',n),'uma']
    a=(overhead(64)-overhead(32))/(3*32)
    b=overhead(32)-3*32*a
    for k in cases:
        d=clean.query('kernel==@k and mode==@m').iloc[0]
        words=int(d.copy_words+d.dma_writes)
        prediction=bench.loc[(k,d['size']),'uma']+a*words+b
        model.append([m,k,words,a,b,prediction,d.cycles,100*(prediction/d.cycles-1)])
pd.DataFrame(model,columns='mode kernel words cycles_per_word intercept estimated measured error_percent'.split()).to_csv(R/'transfer-model.csv',index=False)
models=[]
for keys,d in res.groupby(['mode','scenario','seed']):
    obs=d.set_index('launches').cycles
    for n in (4,8,16,32):
        estimate=obs[1]+(n-1)*(obs[2]-obs[1])
        models.append([*keys,n,estimate,obs[n],100*(estimate/obs[n]-1)])
pd.DataFrame(models,columns='mode scenario seed launches estimated measured error_percent'.split()).to_csv(R/'reuse-model.csv',index=False)
metrics=data.copy()
for metric,a,b in [('lane_on_issue','active_lanes','lane_slots'),('conflict_rate','overlap_conflicts','both_valid')]:
    metrics[metric]=metrics[a]/metrics[b].replace(0,np.nan)
metrics['lane_per_busy']=metrics.active_lanes/(16*metrics.busy_cycles.replace(0,np.nan))
metrics['disjoint']=metrics.eligible-metrics.conflicts
metrics['opportunity_utilization']=metrics.dual/metrics.disjoint.replace(0,np.nan)
metrics['read_fill']=metrics.read_words/(16*metrics.read_lines.replace(0,np.nan))
metrics['store_fill']=metrics.store_words/(16*metrics.store_lines.replace(0,np.nan))
metrics['dma_bytes_per_active_cycle']=4*metrics.dma_writes/metrics.dma_busy.replace(0,np.nan)
metrics.to_csv(R/'metrics.csv',index=False)
if (R/'fpga.csv').exists():
    fp=pd.read_csv(R/'fpga.csv').set_index('mode').loc[list(names)]
    fig,axes=plt.subplots(1,3,figsize=(12,4),layout='constrained')
    for ax,col,label in zip(axes,['lut','bram','pass_mhz'],['LUTs','36 Kb RAM tiles','Highest passing MHz']):
        ax.barh(list(names.values()),fp[col],color=list(colors.values()));ax.set_xlabel(label)
    fig.suptitle('Kria K24 routed addition builds');export(fig,'implementation')
    if 'saif_dynamic_mw' in fp and fp.saif_dynamic_mw.notna().all():
        fig,axes=plt.subplots(1,2,figsize=(10,4),layout='constrained')
        for ax,col,label in zip(axes,['saif_dynamic_mw','saif_total_nj_per_add'],['Estimated dynamic power (mW)','Estimated total energy (nJ/output)']):
            ax.barh(list(names.values()),fp[col],color=list(colors.values()));ax.set_xlabel(label)
        fig.suptitle('K24 at 100 MHz, RTL activity over the host-visible job');export(fig,'energy')

# The useful traffic volume for strided updates includes preservation of the
# untouched words when copying an entire initialized output buffer.
fig,axes=plt.subplots(2,2,figsize=(11,7),layout='constrained')
heavy=metrics[metrics.kernel.isin(cases)]
trans=heavy.query("policy=='status' and reuse==1 and offset==0 and mode in ['split','dma']").copy()
trans['control_and_copy']=trans.cycles-trans.busy_cycles
trans.pivot(index='kernel',columns='mode',values='control_and_copy').rename(columns=names).plot.bar(
    ax=axes[0,0],rot=0,color=[colors['dma'],colors['split']])
axes[0,0].set(title='Time outside GPU execution',ylabel='Host-visible cycles minus busy cycles',xlabel='')
load=heavy.query("mode=='precise' and policy=='read' and bank==0 and traffic==1 and reuse==1 and offset==0")
load.set_index('kernel')[['eligible','conflicts','dual']].rename(columns={'eligible':'Both eligible','conflicts':'Same bank','dual':'Both granted'}).plot.bar(ax=axes[0,1],rot=0)
axes[0,1].set(title='One host read per status poll',ylabel='Cycles',xlabel='')
density=heavy.query("mode=='precise' and policy=='status' and offset==0 and reuse==1").set_index('kernel')
(100*density[['read_fill','store_fill','lane_on_issue','lane_per_busy']]).rename(columns={'read_fill':'Read fill','store_fill':'Store fill','lane_on_issue':'On issue','lane_per_busy':'Per busy cycle'}).plot.bar(ax=axes[1,0],rot=0)
axes[1,0].set(title='Word and lane utilization',ylabel='Percent',xlabel='');axes[1,0].legend(fontsize=8)
ab=one.query("kernel=='mat16' and policy in ['status','legacy'] and mode!='scalar'").pivot(index='mode',columns='policy',values='cycles').loc[['split','dma','uma','conservative','precise']]
ab.rename(index=names).plot.barh(ax=axes[1,1],color=['#836da0','#398177'])
axes[1,1].set(title='Matrix control and arbitration ablation',xlabel='Host-visible cycles',ylabel='')
export(fig,'transactions')

import re
log=R/'controller-tests.log'
if log.exists():
    rows=re.findall(r'PASS mode=(\d+) words=(\d+) seed=(\d+) pairs=(\d+) dual=(\d+) conflict=(\d+)',log.read_text())
    scale=pd.DataFrame(rows,columns='mode words seed pairs dual conflicts'.split()).astype(int)
    scale['KB']=scale.words*4/1024
    scale['dual_percent']=100*scale.dual/scale.pairs
    scale.to_csv(R/'controller-scale.csv',index=False)
    fig,ax=plt.subplots(figsize=(6.5,4),layout='constrained')
    for num,mode in [(1,'conservative'),(2,'precise')]:
        v=scale[scale['mode']==num].groupby('KB').dual_percent.agg(['mean','min','max'])
        ax.errorbar(v.index,v['mean'],yerr=[v['mean']-v['min'],v['max']-v['mean']],marker='o',color=colors[mode],label=names[mode])
    ax.set(xscale='log',xticks=sorted(scale.KB.unique()),xticklabels=[str(int(x)) for x in sorted(scale.KB.unique())],xlabel='Controller capacity (KB), 16 banks',ylabel='Random pairs served concurrently (%)',title='Three seeds per depth, mean and observed range')
    ax.legend();ax.grid(axis='y',alpha=.2);export(fig,'capacity')

if (R/'fpga.csv').exists():
    rows=[]
    for (kernel,n),r in bench.iterrows():
        for mode in names:
            if pd.isna(r[mode]):continue
            outputs=1 if kernel=='reduce' else n*n if kernel in ('mat4','mat16') else n
            t=r[mode]
            rows.append([kernel,n,mode,int(t),outputs,r.scalar/t,r.split/t,r.dma/t,r.uma/t,100*(1-t/r.uma),
                         outputs*1e8/t,outputs*1e8/t/fp.at[mode,'lut']])
    pd.DataFrame(rows,columns='kernel size mode cycles useful_outputs scalar_speedup copy_speedup dma_speedup global_speedup reduction_vs_global_pct outputs_per_second_at_100mhz outputs_per_second_per_lut'.split()).to_csv(R/'normalized.csv',index=False)

traffic_file=R/'controller-traffic.csv'
if traffic_file.exists():
    replay=pd.read_csv(traffic_file)
    subset=replay.query("gpu_words==1 and cpu_period==2 and seed==17")
    fig,ax=plt.subplots(figsize=(7.5,4),layout='constrained')
    t=subset.pivot(index='pattern',columns='mode',values='cycles').loc[['same','opposite','sequential','random']]
    t.index=['Bank 0','Bank 15','Sequential','Random']
    t.rename(columns=names).plot.bar(ax=ax,rot=0,color=[colors[m] for m in t.columns])
    ax.set(ylabel='Cycles for 256 CPU and 256 GPU reads',xlabel='CPU bank sequence',title='Same arrivals and data, different controller policy')
    ax.legend(fontsize=8);export(fig,'traffic')

if (R/'gate-power.csv').exists():
    gate=pd.read_csv(R/'gate-power.csv').set_index('mode')
    selected=[m for m in names if m in gate.index]
    fig,axes=plt.subplots(1,2,figsize=(11,4),layout='constrained')
    for ax,col,old,label in zip(axes,['coverage_percent','dynamic_mw'],['coverage_percent','saif_dynamic_mw'],
                                ['Routed nets matched (%)','Estimated dynamic power (mW)']):
        comparison=pd.DataFrame({'RTL trace':fp.loc[selected,old],'Routed functional trace':gate.loc[selected,col]})
        comparison.rename(index=names).plot.barh(ax=ax,color=['#708698','#008575'])
        ax.set(xlabel=label,ylabel='');ax.legend(fontsize=8)
    fig.suptitle('Same checkpoint and addition workload, different switching traces')
    export(fig,'gate-power')
