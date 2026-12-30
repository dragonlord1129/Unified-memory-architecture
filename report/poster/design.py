import base64,csv,gi,cairo
from pathlib import Path
from xml.sax.saxutils import escape
gi.require_version('Rsvg','2.0')
from gi.repository import Rsvg
root=Path('../..')
S=['<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="841mm" height="594mm" viewBox="0 0 1400 989">']
ink='#163343';teal='#00786E';rust='#AC522E';light='#DCEFEB';paper='#FAF9F4'
def rect(x,y,w,h,c,r=0):S.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}"/>')
def txt(x,y,s,size=19,c=ink,bold=False):S.append(f'<text x="{x}" y="{y}" font-family="Lato, sans-serif" font-size="{size}" font-weight="{700 if bold else 400}" fill="{c}">{escape(s)}</text>')
def line(x,y,X,Y,c=ink):S.append(f'<path d="M{x} {y} L{X} {Y}" stroke="{c}" stroke-width="2" fill="none"/>')
def arrow(x,y,X):line(x,y,X,y,teal);line(X-7,y-5,X,y,teal);line(X-7,y+5,X,y,teal)
def lines(x,y,ss,size=19,step=25):
 for i,s in enumerate(ss):txt(x,y+i*step,s,size)
S=['<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="594mm" height="841mm" viewBox="0 0 1000 1416">']
def center(x,y,s,size,c=ink,b=False):
 txt(x,y,s,size,c,b)
 S[-1]=S[-1].replace('<text ','<text text-anchor="middle" ',1)
def band(x,y,w,s):
 rect(x,y,w,35,ink);txt(x+14,y+24,s,19,'white',True)
def via(x,y,Y):
 line(x,y,x,Y,teal)
 for yy,sign in [(y,1),(Y,-1)]:
  for dx in (-6,6):line(x,yy,x+dx,yy+sign*8,teal)
rect(0,0,1000,1416,paper);rect(0,0,1000,298,ink)
txt(36,34,'NRNA GLOBAL CONFERENCE   /   INFORMATION TECHNOLOGY, DIGITALISATION AND ARTIFICIAL INTELLIGENCE',14,'#A4DFD2',True)
txt(34,85,'Unified Memory Architecture Integrating a',38,'white',True)
txt(34,132,'Five-Stage RV32I Pipeline and a Coalesced SIMT Core',34,'white',True)
txt(36,171,'Bibhav Jha   ·   Saurab Poudel   ·   Prabhat Chaulagain   ·   Prachun Shrestha',20,'white')
txt(36,199,'Institute of Engineering, Pulchowk Campus, Tribhuvan University, Nepal',17,'#A4DFD2')
for x,y,name,email in [
 (35,229,'Bibhav Jha','079bei015.bibhav@pcampus.edu.np'),
 (512,229,'Saurab Poudel','079bei036.saurab@pcampus.edu.np'),
 (35,253,'Prabhat Chaulagain','079bei021.prabhat@pcampus.edu.np'),
 (512,253,'Prachun Shrestha','079bei022.prachun@pcampus.edu.np')]:
 txt(x,y,name+'   ·   '+email,16,'white')
txt(35,281,'Corresponding author   ·   Prof. Dr. Surendra Shrestha   ·   surendra@ioe.edu.np',17,'#A4DFD2',True)
logo=base64.b64encode((root/'report/progress/TU-logo.png').read_bytes()).decode()
rect(902,53,65,78,'white',4)
S.append(f'<image x="906" y="57" width="57" height="70" xlink:href="data:image/png;base64,{logo}"/>')
# Both columns start below the affiliation and author contacts.
S.append('<g transform="translate(0,89) scale(1,0.955)">')
band(34,239,454,'Abstract')
lines(46,305,[
 'A CPU and a GPU can exchange data by sharing',
 'on-chip memory. We implemented a five-stage',
 'RV32I host and a SIMT accelerator that access',
 'the same 16 KB SRAM. Across four kernels, this',
 'design completed jobs in fewer cycles than both',
 'scalar CPU execution and a split-memory GPU',
 'that transfers buffers by DMA.'],19,26)

band(34,511,454,'System architecture')
for x,title,subtitle in [(47,'RV32I CPU','Five-stage pipeline'),(309,'SIMT GPU','4 warps × 16 lanes')]:
 rect(x,582,165,68,light,6)
 center(x+82,609,title,21,ink,True)
 center(x+82,635,subtitle,15)
arrow(212,617,309)
center(260,602,'Launch',15,teal,True)
for x,label in [(129,'32-bit word'),(391,'Masked line')]:
 via(x,650,722)
 center(x,699,label,16,ink,True)
 # Back the label so the vertical connector does not obscure it.
 rect(x-55,677,110,27,paper)
 center(x,697,label,16,teal,True)
rect(47,722,427,60,ink,6)
center(260,759,'Shared-memory controller',23,'white',True)
via(260,782,818)
rect(47,818,427,84,light,6)
center(260,850,'16 KB shared SRAM',23,ink,True)
for i in range(16):
 x=60+i*25
 rect(x,864,23,25,'#BEDBD4',2)
 center(x+11.5,882,str(i),13)
lines(46,936,['The CPU initializes data and launches the GPU via',
 'a memory-mapped register. The GPU groups lane',
 'accesses into line requests. Both clients read and',
 'write the same 16 single-port banks.'],18,25)
band(511,239,455,'Performance   /   four RTL benchmarks')
txt(522,306,'Speedup of shared SRAM',23,ink,True)
txt(522,334,'Baseline cycles ÷ shared SRAM cycles. Higher is faster.',16)
modes=[('scalar','CPU-only','#545086'),('dma','Split SRAM + DMA',rust),('uma','Shared SRAM',teal)]
for x,(_,label,color) in zip([530,700],modes[:2]):
 rect(x,352,13,13,color);txt(x+19,365,'vs '+label,16)
d=list(csv.DictReader((root/'research/bank_study/results/matched.csv').open()))
kernels=[('mat16',16,'Matrix','16 × 16 matrix'),('fir',512,'FIR','Four-tap FIR'),('conv',512,'Conv.','3 × 3 convolution'),('stride',512,'Stride-2','Stride-2 update')]
rows=[]
bottom=618
for tick in range(0,21,5):
 y=bottom-10*tick
 line(563,y,952,y,'#CCD8D5')
 center(543,y+5,str(tick)+'×',14)
for i,(key,n,short,label) in enumerate(kernels):
 row=next(r for r in d if r['kernel']==key and int(r['size'])==n)
 values=[int(row[m]) for m,_,_ in modes]
 rows.append((label,values))
 x=609+i*96
 for j,(_,_,color) in enumerate(modes[:2]):
  ratio=values[j]/values[2]
  top=bottom-10*ratio
  bx=x-32+j*36
  rect(bx,top,28,bottom-top,color)
  center(bx+14,top-6,f'{ratio:.2f}',13,color,True)
 center(x,643,short,16,ink,True)
txt(522,692,'Exact cycles to host-visible output',20,ink,True)
rect(522,710,433,31,light)
txt(528,732,'Kernel',16,ink,True)
columns=[708,818,920]
for x,t in zip(columns,['CPU-only','Split + DMA','Shared']):
 center(x,732,t,15,ink,True)
for i,(label,values) in enumerate(rows):
 y=766+i*29
 txt(528,y,label,15)
 for x,v in zip(columns,values):center(x,y,f'{v:,}',16)
 line(523,y+8,954,y+8,'#DBE4E1')
lines(522,893,['FIR, convolution and stride-2 use benchmark size 512.',
 'Timing starts after initialization. DMA includes input and',
 'output transfers. The host polls for GPU completion.'],16,22)
band(34,1039,454,'Vivado utilization   /   Kria K24')
txt(46,1095,'Routed 16-element addition builds',19,ink,True)
for x,(_,label,color) in zip([46,266],modes[1:]):
 rect(x,1107,11,10,color);txt(x+16,1117,label,14)
f={r['mode']:r for r in csv.DictReader((root/'research/bank_study/results/fpga.csv').open())}
for j,(key,label,maximum) in enumerate([('lut','Look-up tables',12000),('ff','Flip-flops',12000),('bram','Block RAM tiles',8)]):
 y=1142+57*j
 txt(46,y,label,17,ink,True)
 for i,(mode,_,color) in enumerate(modes[1:]):
  value=int(float(f[mode][key]))
  width=274*value/maximum
  rect(47,y+8+i*18,width,11,color)
  txt(56+width,y+18+i*18,f'{value:,}',15,color,True)
lines(46,1317,['Shared SRAM with global arbitration uses 1,556 fewer',
 'LUTs and 782 fewer flip-flops than split SRAM + DMA.',
 'It uses eight block RAM tiles compared with two.'],16,20)
band(511,970,455,'Conclusion')
lines(523,1033,['Matrix multiplication gained most over the CPU (20.12×).',
 'Avoiding DMA transfers mattered most for the stride-2',
 'update (5.91×). Physical-board validation remains open.'],16,21)
band(511,1119,455,'Most cited papers in the project bibliography')
txt(523,1180,'Top three of 20 papers by OpenAlex citation count.',15)
for i,(author,title,ending) in enumerate([
 ('Amdahl (1967)', 'Validity of the single processor approach to',
  'achieving large scale computing capabilities. AFIPS.'),
 ('Che et al. (2009)', 'Rodinia: A benchmark suite for',
  'heterogeneous computing. IEEE IISWC.'),
 ('Williams et al. (2009)', 'Roofline: An insightful visual performance',
  'model for multicore architectures. Communications of the ACM.')]):
 y=1213+53*i
 txt(523,y,author+' · '+title,14,ink,True)
 txt(523,y+17,ending,14)

S.append('</g>')
S.append('</svg>');data=''.join(S).encode();Path('NRNA-UMA.svg').write_bytes(data)
h=Rsvg.Handle.new_from_data(data);w=594*72/25.4;hh=841*72/25.4;s=cairo.PDFSurface('NRNA-UMA.pdf',w,hh);ctx=cairo.Context(s);v=Rsvg.Rectangle();v.width=w;v.height=hh;h.render_document(ctx,v);s.finish()
