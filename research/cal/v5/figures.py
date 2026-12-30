"""Generate the scientific plots from the archived CSVs."""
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
save(fig,'reversals')
rows=list(csv.DictReader((OUT/'summary.csv').open()))
fig,(u,v)=plt.subplots(2,1,figsize=(3.33,2.86),gridspec_kw=dict(hspace=.72))
labels={'one':'One step','two':'Two','three':'Three','six':'Six','cpu':'CPU period','pair':'Pair','one_trace':'One trace','full':'Full','timings':'Totals','ols':'OLS','guard':'Margin','strict':'Strict'}
for ax,name,title,keys in [(u,'periodic','(a)  Periodic tiles · 648 decisions',{'one':(4,-1),'cpu':(4,3),'pair':(3,10),'one_trace':(-13,7),'full':(-7,6),'timings':(2,6),'ols':(3,0)}),(v,'irregular','(b)  Irregular demand · 2,592 decisions',{'one':(4,-1),'two':(2,6),'three':(4,1),'six':(3,5),'guard':(-29,6),'strict':(-7,7),'pair':(-18,-4)})]:
    ax.set_title(title,loc='left',weight='bold',fontsize=7.9,pad=4)
    ax.set_ylabel('Wrong choices')
    ax.yaxis.grid(True,color=grid,lw=.5)
    ax.set_axisbelow(True)
    if name=='periodic':ax.set(xlim=(2.4,20.8),ylim=(-1.2,16.2),xticks=[4,8,12,16,20],yticks=[0,4,8,12,16])
    else:
        ax.set_xscale('log')
        ax.set(xlim=(11,485),ylim=(-20,389),xticks=[15,30,60,120,240,480],yticks=[0,100,200,300])
        ax.xaxis.set_major_formatter(ScalarFormatter())
        ax.minorticks_off()
    for method,offset in keys.items():
        row=next(t for t in rows if t['group']==name and t['method']==method)
        x=int(row['spent'])/1e6;y=int(row['miss'])
        c=rust if method in ('one','pair','ols','timings') else (teal if method in ('cpu','guard','one_trace','full') else navy)
        ax.plot(x,y,'s' if c==rust else 'o',ms=3.8,color=c)
        ax.annotate(labels[method],(x,y),xytext=offset,textcoords='offset points',fontsize=6.6,color=c,va='center')
    ax.set_xlabel('Calibration and fallback (million cycles)',fontsize=7.2)
save(fig,'cost')

# Compare the source of the error at a new RTL crossover and at a measured FIR point.
near=OUT/'odd/near'
def selected(path):
    with path.open() as stream:
        return [r for r in csv.DictReader(stream) if (r['n'],r['blocks'],r['gap'],r['pace'])==('80','2','2','0')]
y=selected(near/'predictions.csv')
raw=selected(near/'targets.csv')
def delta(values):
    return values[2]-min(values[:2])
forecasts=[next(delta([float(x[a]) for a in 'GPD']) for x in y if x['R']=='68' and x['method']==method)
           for method in ('adjacent','odd')]
actual=delta([next(int(x['cycles']) for x in raw if x['reuse']=='68' and int(x['mode'])==m) for m in range(3)])
with (OUT/'capture/measured.csv').open() as f:
    board={(x['image'], x['architecture'], int(x['R'])):(int(x['cycles']),int(x['period'])) for x in csv.DictReader(f) if x['image'].startswith('fir')}
def fir(m):
    t,a=board['fir_cal',m,3]
    b=board['fir_cal',m,4][1]
    return [t+10*a,t+5*b,board['fir_long',m,13][0]]
gaps=[d-p for d,p in zip(fir('D'),fir('P'))]
fig,(u,v)=plt.subplots(1,2,figsize=(3.45,1.42),gridspec_kw={'wspace':.47})
for ax,title,labels,values,limits in [
    (u,'(a)  RTL · 68 launches',['Adjacent','Odd pair','RTL'],forecasts+[actual],(-50,67)),
    (v,'(b)  FIR · 13 launches',['One step','Two phases','KD240'],gaps,(-3200,1690))]:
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
