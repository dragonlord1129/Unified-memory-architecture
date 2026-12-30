from pathlib import Path
import os,json,numpy as np,matplotlib.pyplot as plt
os.chdir(Path(__file__).parent)
plt.rcParams.update({'font.size':8,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
d=json.load(open('measurements.json'))
a=np.loadtxt('optical_samples.csv',delimiter=',',skiprows=1)
assert np.allclose(a[:,5:7],a[:,7:9]) and np.allclose(a[:,5:7],a[:,9:11])
print(100*np.linalg.norm(a[:,5:7]-a[:,1:3])/np.linalg.norm(a[:,1:3]))
f,axs=plt.subplots(1,2,figsize=(3.42,1.95),layout='constrained')
for ax,i,t in zip(axs,[3,5],['Dispersed','Fixed-point FIR']):
 ax.scatter(*a[::2,i:i+2].T,s=3,color='#11637a',linewidths=0,alpha=.72)
 ax.scatter(*a[::2,1:3].T,s=24,marker='+',lw=.9,color='#b5430d')
 ax.set(xlim=(-2,2),ylim=(-2,2),xticks=[-2,0,2],yticks=[-2,0,2],xlabel='In-phase',aspect='equal')
 ax.set_title(t,fontsize=8);ax.grid(alpha=.22)
axs[0].set_ylabel('Quadrature')
f.savefig('../symbols.pdf')
f,ax=plt.subplots(figsize=(3.43,1.86),layout='constrained')
p=np.array([[v[k] for k in ('marker_ms','full_fpga_ms','host_ms')] for v in d['frame_metrics'].values()])
for i,(c,l) in enumerate(zip(['#114963','#4d9f9a','#d6dce1'],['Marker','Other FPGA','Outside FPGA'])):
 ax.barh([2,1,0],p[:,i]-(p[:,i-1] if i else 0),left=p[:,i-1] if i else 0,color=c,label=l,height=.58)
ax.set(yticks=[2,1,0],yticklabels=['Shared','Serial','Overlap'],xlabel='Frame time (ms)',xlim=(0,325))
ax.legend(ncol=3,loc='lower right',bbox_to_anchor=(1.04,1),frameon=False,fontsize=7,columnspacing=.8,handlelength=1)
f.savefig('../time.pdf')
