"""Offline notebook smoke test. Synthetic MMIO replies never leave a temp folder."""
import sys,types,json,tempfile,shutil,contextlib,io,zipfile
from pathlib import Path
from audit import check,root
board=root.parents[2]/'build/v8/board'
nb=json.loads((board/'KD240_Control_v8.ipynb').read_text())
assert all(not c.get('outputs') and c.get('execution_count') is None for c in nb['cells'])
class Overlay:
    def __init__(self,name,download=False):
        assert not download
        self.cfg=json.loads(Path(name).with_suffix('.json').read_text())
        self.ip_dict={ip:dict(phys_addr=0xa0000000+i*4096) for i,ip in enumerate(('uma_0','dma_0'))}
        self.clock_dict=[{}]
    def download(self):
        global current
        current=self.cfg
    def is_loaded(self):return True
class MMIO:
    def __init__(self,base,size):
        self.split=(base-0xa0000000)//4096
        self.reg={0x24:0x43414c01,0x28:self.split,0x48:current['id'],0x30:0,4:0}
    def read(self,a):return self.reg[a]
    def write(self,a,cmd):
        assert a==0
        row=current['records'][f'{self.split}-{cmd}']
        self.reg[0x30]+=1
        self.reg[0x2c]=cmd
        self.reg[4]=2
        self.reg.update(zip([*range(8,36,4),*range(52,76,4)],row['stats']))
        self.reg.update({0x800+i*4:v for i,v in enumerate(row['expected'])})
sys.modules['pynq']=types.SimpleNamespace(Overlay=Overlay,MMIO=MMIO,Clocks=types.SimpleNamespace(fclk0_mhz=100.0),__version__='MOCK')
sys.modules['IPython.display']=types.SimpleNamespace(HTML=str,display=lambda x:None)
import os
with tempfile.TemporaryDirectory() as tmp,contextlib.chdir(tmp),contextlib.redirect_stdout(io.StringIO()):
    with zipfile.ZipFile(board.parent/'KD240_Control_v8.zip') as z:
        assert all('/' not in n for n in z.namelist())
        z.extractall()
    Path('mock-board').write_text('MOCK KD240')
    scope={}
    for cell in nb['cells']:
        if cell['cell_type']=='code':
            src=''.join(cell['source']).replace('/proc/device-tree/model','mock-board')
            exec(compile(src,'notebook','exec'),scope)
    assert len(scope['rows'])==3 and all(a==b==g for r,p,d,a,b,g,w in scope['rows'])
    capture=scope['results']
    check(capture)
    path=capture/'cal12.jsonl'
    data=path.read_text().splitlines()
    row=json.loads(data[1]);row['stats'][0]+=1;data[1]=json.dumps(row)
    path.write_text('\n'.join(data))
    try:check(capture)
    except AssertionError:pass
    else:raise RuntimeError('corrupted timing accepted')
print('PASS offline PYNQ notebook and corruption rejection (simulated replies only)')
