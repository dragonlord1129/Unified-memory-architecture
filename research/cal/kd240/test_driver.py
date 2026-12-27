"""Exercise board-side checks on archived responses, including corruptions."""
from verify import trial
from pack import CASES,pack
from pathlib import Path
from tempfile import TemporaryDirectory
import json
class Fake:
    def __init__(self,cfg,s,corrupt):
        self.cfg=cfg
        self.s=s
        self.reg={0x24:0x43414c01,0x28:s,0x48:cfg['id'],4:0,0x30:0xffffffff}
        self.corrupt=corrupt
    def write(self,off,cmd):
        assert off==0
        x=self.cfg['records'][f'{self.s}-{cmd}']
        self.reg.update({4:2,0x30:0,0x2c:cmd})
        self.reg.update(zip((*range(8,36,4),*range(52,76,4)),x['stats']))
        self.reg.update(zip(range(2048,4096,4),x['expected']))
        if self.corrupt:self.reg[self.corrupt]^=1
    def read(self,off):return self.reg[off]
with TemporaryDirectory() as tmp:
    for name in CASES:
        folder=Path(tmp)/name
        pack(name,folder)
        cfg=json.loads((folder/'expected.json').read_text())
        for s in (0,1):
            for cmd in (26,27):
                for corrupt in (None,0x30,0x34,0x800,0xffc):
                    try:trial(Fake(cfg,s,corrupt),s,cmd,cfg)
                    except RuntimeError:
                        if not corrupt:raise
                    else:assert not corrupt
print('Offline driver checks passed',4*len(CASES),'nominal',16*len(CASES),'negative')
