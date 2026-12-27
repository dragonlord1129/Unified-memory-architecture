"""Execute all notebook cells against an isolated MMIO test double. Never programs a board."""
import contextlib,hashlib,io,json,os,sys,tempfile,types
from pathlib import Path
from unittest.mock import patch
from notebook import make
from compare import review
import nbformat
import IPython.display
ref=Path(__file__).resolve().parents[3]/'results/cal/kd240/expected'
class Overlay:
    current=None
    count=0
    def __init__(self,filename,download=True):
        self.path=Path(filename)
        self.ip_dict={key:dict(phys_addr=0xa0000000+i*4096,addr_range=4096) for i,key in enumerate(('uma_0','dma_0'))}
        if download:
            Overlay.current=self;Overlay.count+=1
            self.cfg=json.loads(self.path.with_suffix('.json').read_text())
    def is_loaded(self):return self is Overlay.current
class MMIO:
    corrupt=None
    def __init__(self,addr,size):
        self.s=(addr-0xa0000000)//4096
        self.cfg=Overlay.current.cfg
        self.reg={0x24:0x43414c01,0x28:self.s,0x48:self.cfg['id'],4:0,0x30:0xffffffff}
    def write(self,addr,cmd):
        assert addr==0 and cmd in (26,27)
        x=self.cfg['records'][f'{self.s}-{cmd}']
        self.reg.update({4:2,0x30:(self.reg[0x30]+1)%2**32,0x2c:cmd})
        self.reg.update(zip((*range(8,36,4),*range(52,76,4)),x['stats']))
        self.reg.update(zip(range(2048,4096,4),x['expected']))
        if self.corrupt:self.reg[self.corrupt]^=1
    def read(self,addr):return self.reg[addr]
fake=types.SimpleNamespace(Overlay=Overlay,MMIO=MMIO,Clocks=types.SimpleNamespace(fclk0_mhz=99.999001),__version__='TEST')
def test(stage):
    os.chdir(stage)
    manifest={}
    if len(sys.argv)>1:
        import shutil
        src=Path(sys.argv[1])
        shutil.copyfile(src/'KD240_CAL.ipynb','KD240_CAL.ipynb')
        (stage/'overlays').symlink_to(src/'overlays')
    else:
        (stage/'overlays').mkdir()
        for cfg in sorted(ref.glob('*.json')):
            record=json.loads(cfg.read_text())
            info=dict(id=record['id'],sha256={})
            for ext in ('bit','hwh','json'):
                path=Path('overlays')/(cfg.stem+'.'+ext)
                path.write_bytes(cfg.read_bytes() if ext=='json' else b'test data')
                info['sha256'][str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
            manifest[cfg.stem]=info
        Path('manifest.json').write_text(json.dumps(manifest))
        make(stage)
    nb=nbformat.read('KD240_CAL.ipynb',as_version=4);nbformat.validate(nb)
    read=Path.read_bytes
    ns={}
    with patch.dict(sys.modules,{'pynq':fake}),patch.object(IPython.display,'display',lambda x:None),patch.object(Path,'read_bytes',lambda path:b'KD240 mock' if str(path)=='/proc/device-tree/model' else read(path)):
        for c in nb.cells:
            if c.cell_type=='code':exec(compile(c.source,c.id,'exec'),ns)
        assert Overlay.count==11
        review(sorted(ns['OUT'].glob('*.jsonl')))
        assert json.loads((ns['OUT']/'verdict.json').read_text())['words']==675840
        for addr in (0x30,0x34,0x40,0x800,0xffc):
            MMIO.corrupt=addr
            try:ns['sample'](MMIO(0xa0000000,4096),0,26,Overlay.current.cfg)
            except RuntimeError:pass
            else:raise AssertionError(addr)
    print('PASS: notebook schema, mock replay, exported logs and five injected faults')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as stage:test(Path(stage))
