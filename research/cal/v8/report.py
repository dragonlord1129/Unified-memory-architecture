"""Compute predictions exclusively from measured short batches."""
from IPython.display import display,HTML
import csv,shutil
times={}
for name,commands in observed.items():
    config=json.loads((root/(name+'.json')).read_text())
    for (split,cmd),stats in commands.items():
        r=config['records'][f'{split}-{cmd}']['reuse']
        times[r,split]=stats[0]
assert sorted(times)==[(r,s) for r in (1,2,3,67,68,69) for s in (0,1)]
def gap(r):return times[r,1]-times[r,0]
def winner(g):return 'Shared' if g>0 else 'DMA' if g<0 else 'Tie'
rows=[]
for r in (67,68,69):
    adjacent=gap(3)+(r-3)*(gap(3)-gap(2))
    odd=gap(3)+(r-3)*(gap(3)-gap(1))/2
    rows.append([r,times[r,0],times[r,1],adjacent,odd,gap(r),winner(gap(r))])
with (results/'gaps.csv').open('x',newline='') as f:
    w=csv.writer(f)
    w.writerow(['launches','shared','dma','adjacent_gap','odd_gap','measured_gap','winner'])
    w.writerows(rows)
shutil.make_archive(str(results),'zip',results)
def show():
    html='<div style="max-width:880px;font:15px/1.55 sans-serif"><h2>Equalized return addresses · KD240</h2>'
    html+='<p>FPGA cycles per batch. A positive gap favors shared SRAM. A negative gap favors DMA.</p>'
    html+='<table style="font-size:14px;width:100%"><tr>'+''.join('<th>'+x+'</th>' for x in ('Launches','Shared','DMA','Adjacent gap','Odd gap','Measured gap','Winner'))+'</tr>'
    for r,p,d,a,o,g,label in rows:
        html+='<tr>'+''.join('<td style="padding:9px;color:'+color+'">'+v+'</td>' for v,color in
            [(str(r),'inherit'),(f'{p:,}','inherit'),(f'{d:,}','inherit')]+[(f'{z:+.0f}', '#b14017' if winner(z)!=label else 'inherit') for z in (a,o,g)]+[(label,'#118473')])+'</tr>'
    html+='</table><p><b>At 68 launches</b> the adjacent estimate favors '+winner(rows[1][3])+'. The odd estimate favors '+winner(rows[1][4])+'. The board favors '+rows[1][-1]+' by '+str(abs(gap(68)))+' cycles.</p>'
    html+='<p>30 trials per condition · 360 verified batches · 115,200 output words. Orange marks a wrong prediction. Host setup and readback are excluded.</p></div>'
    html+='<h3>Original versus equalized firmware</h3><p>Adjacent prediction error in cycles (prediction minus observed gap). Original data are archived KD240 measurements. Equalized data come from the current run.</p>'
    html+='<table><tr><th>Launches</th><th>Original error</th><th>Equalized error</th></tr>'
    for r,_,_,a,_,g,_ in rows:
        html+=f'<tr><td>{r}</td><td>{original[r][0]-original[r][1]:+}</td><td>{a-g:+}</td></tr>'
    html+='</table>'
    display(HTML(html))
    print('Saved capture:',str(results)+'.zip')
show()
