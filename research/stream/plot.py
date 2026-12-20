"""Render measured engine states and the fitted break-even relation."""
import csv
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from measure import OUT


def rows(file):
    with (OUT/file).open() as f:
        return [r for r in csv.DictReader(f) if r['kernel']=='fir' and r['size']=='128']


ink, teal, orange, blue = '#182d48', '#08796d', '#c15b12', '#3066b0'
plt.rcParams.update({'font.size':9, 'text.color':ink,'axes.labelcolor':ink,
    'xtick.color':ink,'ytick.color':ink,'axes.edgecolor':'#ccd5dc',
    'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
fig,(ax,bx) = plt.subplots(2,1,figsize=(7.2,5.6))
fig.subplots_adjust(left=.16,right=.97,top=.87,bottom=.10,hspace=.87)
edges = rows('edges.csv')
runs = rows('runs.csv')
ax.set_title('a   Four FIR jobs, 128 outputs each, one launch per job',loc='left',weight='bold',pad=26)
for level,mode in enumerate(('uma','overlap','serial')):
    events = [(int(e['cycle']),int(e['state'])) for e in edges if e['mode']==mode]
    end = int(next(r['cycles'] for r in runs if r['jobs']=='4' and r['blocks']=='0'
                   and r['mode']==mode and r['reuse']=='1'))
    for (start,state),(stop,_) in zip(events,events[1:]):
        for bit,color in [(1,teal),(2,blue),(4,orange)]:
            if state & bit:
                ax.broken_barh([(start,stop-start)],(level+(.02 if bit==1 else -.32),.30),
                               facecolors=color)
    ax.text(end+35,level,f'{end:,}',va='center',weight='bold',fontsize=8)
ax.set_yticks([0,1,2],['UMA','Overlap DMA','Serial DMA'])
ax.set(xlim=(0,5700),ylim=(-.5,2.5),xlabel='Cycles from first marker')
ax.legend(handles=[Patch(color=c,label=l) for c,l in
    [(teal,'GPU busy'),(blue,'Host to device'),(orange,'Device to host')]],
    ncol=3,loc='lower left',bbox_to_anchor=(0,1),frameon=False,borderaxespad=0)

fit = next(r for r in rows('crossovers.csv') if r['blocks']=='6')
first = int(fit['first_dma_win'])
bx.set_title(f'b   With 96 CPU scratch reads per launch, DMA first wins at {first}',loc='left',weight='bold',pad=10)
x = [1,64]
y = [int(fit['gap1'])-(r-1)*int(fit['saved_per_repeat']) for r in x]
bx.axhline(0,color=ink,lw=.8)
bx.plot(x,y,color=blue,lw=1.6,label='Model')
samples = {(int(r['reuse']),r['mode']):int(r['cycles']) for r in runs+rows('boundary.csv')
           if r['blocks']=='6' and r['jobs']=='4'}
xs = sorted({r for r,m in samples})
bx.scatter(xs,[samples[r,'overlap']-samples[r,'uma'] for r in xs],
           facecolors='white',edgecolors=blue,zorder=4,label='RTL')
bx.text(63,500,'UMA faster',ha='right',color=teal,weight='bold')
bx.text(63,-750,'DMA faster',ha='right',color=orange,weight='bold')
note = '\n'.join(f"{r} launches   {samples[r,'overlap']-samples[r,'uma']:+d} cycles"
                 for r in (first-1,first))
bx.annotate(note,xy=(first-.5,0),xytext=(first+5,980),
            arrowprops=dict(arrowstyle='->',color=ink),fontsize=8)
bx.set(xlim=(0,65),ylim=(-2900,2050),xlabel='Launches per resident job',
       ylabel='Overlap DMA − UMA\n(cycles)',xticks=[1,8,16,24,32,40,48,56,64])
bx.legend(loc='lower left',frameon=False)
for a in (ax,bx):
    a.grid(axis='x',color='#e3ebef',lw=.6)
    a.set_axisbelow(True)
for ext in ('pdf','png'):
    fig.savefig(OUT/f'crossover.{ext}',dpi=200,bbox_inches='tight')
