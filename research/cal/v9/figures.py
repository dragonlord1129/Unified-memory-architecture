"""Generate the scientific plots from the archived CSVs."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"v5"))
from experiment import *
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import ScalarFormatter
dest=Path(sys.argv[1]);dest.mkdir(exist_ok=True,parents=True)
mpl.rcParams.update({'pdf.fonttype':42,'font.family':'DejaVu Sans','font.size':7.4,
 'axes.spines.right':False,'axes.spines.top':False,'axes.linewidth':.6,'axes.edgecolor':'#405369',
 'xtick.major.size':2,'ytick.major.size':2,'xtick.major.width':.6,'ytick.major.width':.6,
 'axes.labelpad':2,'legend.frameon':False,'lines.linewidth':.8})
navy='#16364f';teal='#006f64';rust='#ae400b';grey='#687f93';grid='#dfe5eb'
def save(f,name):
    f.savefig(dest/(name+'.pdf'),bbox_inches='tight',pad_inches=.025)
    plt.close(f)
a=table(OUT.parent/'rtl/alternate.csv')|table(OUT.parent/'rtl/triple.csv')
b=table(OUT/'priority.csv')
pts=[]
for k,n,j,r,bb,s,m,g,d in a:
    if m!=2 or r<=(4 if s=='alternate' else 8):continue
    p=(k,n,j,bb,s,g,d)
    def metric(data):
        t=[sample(data,p,r,i)[0] for i in range(3)]
        return (t[2]-min(t[:2]))*100/t[2]
    pts.append((metric(a),metric(b)))
assert len(pts)==816
fig,ax=plt.subplots(figsize=(3.3,1.87))
ax.set(xlim=(-36,70),ylim=(-68,76),xticks=[-30,-15,0,15,30,45,60],yticks=[-60,-30,0,30,60],
       xlabel='Alternating priority · gap (%)',ylabel='CPU first · gap (%)')
ax.axvline(0,color=navy,lw=.65);ax.axhline(0,color=navy,lw=.65)
ax.plot([-36,70],[-36,70],lw=.55,color=grey,ls='--')
for cls,c,mk in [(0,'#92a7b8','o'),(1,teal,'^'),(-1,rust,'v')]:
    marks=[(x,y) for x,y in pts if (0 if x*y>0 else (1 if y>0 else -1))==cls]
    ax.scatter(*zip(*marks),s=5 if not cls else 12,color=c,marker=mk,edgecolors='none',alpha=.75 if not cls else .95)
for x,y,t,c in [(-34,62,'11 → shared',teal),(22,-56,'108 → DMA',rust)]:
    ax.text(x,y,t,color=c,weight='bold',fontsize=7.4,va='center')
ax.text(3,62,'Both favor sharing',fontsize=7,color=navy)
save(fig,'reversals')
from matplotlib.patches import Rectangle
fig,ax=plt.subplots(figsize=(3.45,1.64))
ax.set(xlim=(0,100),ylim=(0,100))
ax.axis('off')
def box(x,y,w,h,label,edge=navy,fill='#e9f0f8'):
    ax.add_patch(Rectangle((x,y),w,h,fc=fill,ec=edge,lw=.65))
    ax.text(x+w/2,y+h/2,label,ha='center',va='center',fontsize=6.8,color=edge)
def link(x,y,u,v):
    ax.annotate('',(x,y),(u,v),arrowprops=dict(arrowstyle='<->',lw=.65,color=navy,shrinkA=0,shrinkB=0,mutation_scale=6))
for x,title in [(0,'Shared SRAM'),(54,'Private SRAM + DMA')]:
    ax.text(x+23,95,title,weight='bold',ha='center',color=navy,fontsize=7.4)
    box(x+1,72,17,14,'RV32I')
    box(x+28,72,17,14,'SIMT')
    link(x+18,79,x+28,79)
    for i in (9.5,36.5):link(x+i,72,x+i,61)
box(1,47,44,14,'Grant arbiter',teal,'#e3f6f1')
link(23,47,23,37)
box(1,23,44,14,'16 KiB · 16 banks',teal,'#e3f6f1')
for x in (55,82):
    box(x,47,17,14,'8 KiB',rust,'#fff2e9')
    link(x+8.5,47,x+8.5,37)
box(55,23,44,14,'DMA engine',rust,'#fff2e9')
ax.text(50,7,'Final buffer by launch count     1 → B     2 → A     3 → B',fontsize=6.6,ha='center',color=navy)
save(fig,'architecture')
with (OUT.parent/'v6/capture/gaps.csv').open() as f:rows=list(csv.DictReader(f))
with (OUT.parent/'v8/capture/gaps.csv').open() as f: padded=list(csv.DictReader(f))
assert len(padded)==len(rows)==3
for a,b in zip(rows,padded):
    assert a['launches']==b['launches']
    assert float(a['odd_gap'])==float(b['measured_gap'])==float(b['adjacent_gap'])==float(b['odd_gap'])
    a['padded']=b['measured_gap']
fig,(ax,err)=plt.subplots(1,2,figsize=(3.46,1.53),gridspec_kw={'width_ratios':[1.85,1],'wspace':.52})
ax.set(xticks=[67,68,69],yticks=[-100,-50,0,50,100],xlim=(66.9,69.12),ylim=(-105,116),xlabel='Launches',ylabel='Gap (cycles)')
ax.axhline(0,c=grey,ls=':',lw=.9)
for k,label,c,sym,ls,size in [('adjacent_gap','Orig. adjacent',rust,'^','--',4),('measured_gap','Orig. board',navy,'o','-',6),('padded','Padded board',teal,'x',':',4)]:
    ax.plot([int(r['launches']) for r in rows],[float(r[k]) for r in rows],ls=ls,c=c,marker=sym,ms=size,mfc='white',label=label,lw=1)
ax.legend(loc='lower left',fontsize=5.9,handlelength=1,borderaxespad=0.1,labelspacing=.16)
ax.text(68.08,50,'+41',color=rust,fontsize=7)
err.set(xticks=[67,68,69],yticks=[0,30,60],ylim=(-6,86),xlim=(66.65,69.35),xlabel='Launches',ylabel='Adj. error (cycles)')
for group,col,m in [(rows,rust,'^'),(padded,teal,'x')]:
    e=[int(r['adjacent_gap'])-int(r['measured_gap']) for r in group]
    err.plot([67,68,69],e,c=col,marker=m,ms=4,lw=1)
    for x,y in zip([67,68,69],e):err.text(x,y+6,str(y),color=col,ha='center',fontsize=6.5)
err.text(68,49,'Original',color=rust,ha='center',fontsize=6.5)
err.text(68,18,'Padded',color=teal,ha='center',fontsize=6.5)
save(fig,'gaps')
