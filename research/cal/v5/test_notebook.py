"""Offline notebook API contract test. Scratch fixture data never enters board measurements."""
import tempfile,sys,shutil,os,json,types,contextlib,io,zipfile
from pathlib import Path
from unittest.mock import patch

def exercise(source,all_images,bad=False):
    class StubOverlay:
        def __init__(self,file,download=False):
            self.ip_dict={s:dict(phys_addr=0xa0000000+i*4096) for i,s in enumerate(['uma_0','dma_0'])}
            self.clock_dict={0:{}}
            self.path=Path(file).with_suffix('.json')
        def download(self):
            nonlocal cfg
            cfg=json.loads(self.path.read_text())
        def is_loaded(self):return bool(cfg)
    class StubPort:
        def __init__(self,a,size):
            self.split=(a-0xa0000000)//4096
            self.n=0
        def write(self,r,v):
            assert r==0
            self.n+=1
            self.rec=cfg['records'][str(self.split)+'-'+str(v)]
            self.cmd=v
        def read(self,reg):
            if reg==0x24:return 0x43414c01
            if reg==0x28:return self.split
            if reg==0x48:return cfg['id']
            if reg==0x30:return self.n
            if reg==0x2c:return self.cmd
            if reg==4:return 2 if self.n else 0
            if reg>=0x800:return self.rec['expected'][(reg-0x800)//4] ^ int(bad)
            return self.rec['stats'][(reg-8)//4 if reg<36 else 7+(reg-52)//4]
    cfg=None
    module=types.SimpleNamespace(__version__='offline-test',Overlay=StubOverlay,MMIO=StubPort,Clocks=types.SimpleNamespace(fclk0_mhz=99.999))
    display=types.SimpleNamespace(display=lambda *x:None,HTML=str,FileLink=str)
    old=Path.cwd()
    text=Path.read_text
    def sample(self,*a,**kw):
        return "KD240 offline test" if str(self)=='/proc/device-tree/model' else text(self,*a,**kw)
    with tempfile.TemporaryDirectory() as temp:
        try:
            for child in source.iterdir():
                if child.is_file() and child.suffix in ['.hwh','.bit','.json']:shutil.copy(child,temp)
            os.chdir(temp)
            ns={}
            with patch.dict(sys.modules,{'pynq':module,'IPython.display':display}),patch.object(Path,'read_text',sample),contextlib.redirect_stdout(io.StringIO()):
                for cell in json.loads((source/'KD240_Phase.ipynb').read_text())['cells']:
                    if cell['cell_type']=='code':
                        exec(compile(''.join(cell['source']),'cell','exec'),ns)
                        ns['RUN_ALL']=all_images
            assert not bad
            assert sum(len(x) for x in ns['observed'].values())==(28 if all_images else 10)
            with zipfile.ZipFile(ns['bundle']) as archive:
                assert len(archive.namelist())==(5 if all_images else 2)
                assert archive.testzip() is None
        finally:os.chdir(old)
if __name__=='__main__':
    base=Path(sys.argv[1]).resolve()
    exercise(base,False);exercise(base,True)
    try:exercise(base,False,True)
    except RuntimeError as e:assert 'Readback mismatch' in str(e)
    else:raise AssertionError('corrupted word was not rejected')
    print('PASS offline interface tests only: image-only, full and corrupted readback.')
