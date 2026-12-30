"""Generate Fig. 3 using measured PYNQ gaps from both captures."""
import csv,sys
from pathlib import Path
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
dest=Path(sys.argv[1]);dest.mkdir(exist_ok=True,parents=True)
OUT=Path(__file__).resolve().parents[3]/'results/cal/v5'
mpl.rcParams.update({'pdf.fonttype':42,'font.family':'DejaVu Sans','font.size':7.4,
 'axes.spines.right':False,'axes.spines.top':False,'axes.linewidth':.6,'axes.edgecolor':'#405369',
 'xtick.major.size':2,'ytick.major.size':2,'xtick.major.width':.6,'ytick.major.width':.6,
 'axes.labelpad':2,'legend.frameon':False,'lines.linewidth':.8})
navy='#16364f';teal='#006f64';rust='#ae400b';grey='#687f93';grid='#dfe5eb'
def save(f,name):
    f.savefig(dest/(name+'.pdf'),bbox_inches='tight',pad_inches=.025)
    plt.close(f)
with (OUT.parent/'v6/capture/gaps.csv').open() as f:
    row,=[r for r in csv.DictReader(f) if r['launches']=='68']
vals=[float(row[k]) for k in ('adjacent_gap','odd_gap','measured_gap')]
with (OUT/'capture/measured.csv').open() as f:
    board={(x['image'], x['architecture'], int(x['R'])):(int(x['cycles']),int(x['period'])) for x in csv.DictReader(f) if x['image'].startswith('fir')}
def fir(m):
    t,a=board['fir_cal',m,3]
    b=board['fir_cal',m,4][1]
    return [t+10*a,t+5*b,board['fir_long',m,13][0]]
gaps=[d-p for d,p in zip(fir('D'),fir('P'))]
fig,(u,v)=plt.subplots(1,2,figsize=(3.45,1.42),gridspec_kw={'wspace':.47})
for ax,title,labels,values,limits in [
    (u,'(a)  Difference · 68',['Adjacent','Odd pair','KD240'],vals,(-50,67)),
    (v,'(b)  FIR · 13',['One step','Two phases','KD240'],gaps,(-3200,1690))]:
    ax.set_title(title,fontsize=7.1,weight='bold',loc='left',pad=4)
    ax.set_xlim(*limits)
    ax.axvline(0,ymin=.122,color=navy,lw=.7)
    ax.set_ylim(-.66,2.5)
    ax.set_xticks([]);ax.set_yticks([])
    ax.spines['bottom'].set_visible(False);ax.spines['left'].set_visible(False)
    for pos,(name,value,col) in enumerate(zip(labels,values,[rust,teal,navy])):
        y0=1.98-pos
        ax.barh(y0,value,height=.27,color=col)
        ax.text(.01,y0+.24,name,va='bottom',transform=ax.get_yaxis_transform(),fontsize=6.8,color=navy)
        ax.annotate(f'{value:+,.0f}',(value,y0),xytext=(2 if value>0 else -2,0),textcoords='offset points',
                    ha='left' if value>0 else 'right',va='center',color=col,weight='bold',fontsize=6.6)
    ax.text(.5,-.54,'DMA  ←  0  →  Sharing',transform=ax.get_yaxis_transform(),ha='center',fontsize=6.4,color=grey)
save(fig,'gaps')
