"""Validate Vivado route, timing, DRC, utilization, hardware handoff and firmware provenance."""
import csv,hashlib,json,re,shutil,sys,tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
from pack import CASES,ROOT,pack
BASE=ROOT/'build/cal/kd240'
def require(ok,msg):
    if not ok:raise ValueError(msg)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify_reports(folder):
    t,u,d,r=[(folder/f'{x}.rpt').read_text() for x in ('timing','utilization','drc','route')]
    require('All user specified timing constraints are met.' in t and 'xck24-ubva530-2LV-c' in u,'timing/device')
    require('Design State : Fully Routed' in d and 'Design State : Routed' in u,'design state')
    checks=dict(re.findall(r'checking (\w+) \((\d+)\)',t))
    require(len(checks)>=12 and not any(map(int,checks.values())),str(checks))
    require(re.search(r'clk_pl_0\s+\{0.000 5.000\}\s+10.000\s+100.000',t),'PL clock')
    a=t.split('| Design Timing Summary')[-1].split('TNS(ns)')[1].splitlines()[2].split()
    require(len(a)==12 and all(float(a[i])>=0 for i in [0,4,8]) and
            all(float(a[i])==0 for i in (1,2,5,6,9,10)) and all(int(a[i])>0 for i in (3,7,11)),str(a))
    row=dict(WNS_ns=a[0],WHS_ns=a[4],WPWS_ns=a[8],TNS_ns=a[1],THS_ns=a[5],TPWS_ns=a[9],setup_endpoints=a[3],hold_endpoints=a[7],pulse_endpoints=a[11],unconstrained=checks['unconstrained_internal_endpoints'])
    def count(k):return int(re.search(r'# of '+k+r'\.+\s*:\s*(\d+)',r)[1])
    row['routed_nets']=count('fully routed nets')
    require(row['routed_nets']==count('routable nets')>0 and count('nets with routing errors')==0,'route errors')
    require(not re.search(r'\|\s*(Error|Critical Warning)\s*\|',d,re.I),'DRC severity')
    warns=re.findall(r'^\| (\S+)\s*\| Warning\s*\|[^|]+\|\s*(\d+)\s*\|',d,re.M)
    row['DRC_warnings']=sum(int(n) for k,n in warns)
    require(row['DRC_warnings']==int(re.search('Checks found: (\\d+)',d)[1]),'unreviewed DRC class')
    row['DRC_rules']=' '.join(k+'='+n for k,n in warns)
    for key,term in [('LUT','CLB LUTs'),('FF','CLB Registers'),('BRAM','Block RAM Tile'),('DSP','DSPs'),('CLB','CLB')]:
        line=next(s for s in u.splitlines() if s.startswith('| '+term+' ') and s.split('|')[1].strip()==term)
        vals=[v.strip() for v in line.split('|')]
        require(0<float(vals[2])<=float(vals[-3]),line)
        row[key]=vals[2];row[key+'_pct']=vals[-2]
    return row

def verify(folder):
    row=verify_reports(folder)
    tree=ET.parse(folder/'uma.hwh')
    for i,name in enumerate(('uma_0','dma_0')):
        region=tree.find(f".//MEMRANGE[@INSTANCE='{name}']")
        addr=0xa0000000+4096*i
        require(int(region.get('BASEVALUE'),0)==addr and int(region.get('HIGHVALUE'),0)==addr+4095,name)
        clk=tree.find(f".//MODULE[@INSTANCE='{name}']//PORT[@NAME='s_axi_aclk']")
        hz=int(clk.get('CLKFREQUENCY'))
        require(99990000<=hz<=100010000 and clk.get('SIGNAME').endswith('pl_clk0'),'clock')
        row['HWH_Hz']=hz
    require(tree.find(".//MODULE[@INSTANCE='rst_100m']//PARAMETER[@NAME='C_EXT_RESET_HIGH']").get('VALUE')=='0','reset polarity')
    raw=(folder/'uma.bit').read_bytes()
    pos=4+int.from_bytes(raw[:2],'big')
    meta={}
    for k in b'abcde':
        require(raw[pos]==k,'header')
        width=4 if k==101 else 2
        n=int.from_bytes(raw[pos+1:pos+1+width],'big');pos+=width+1
        meta[chr(k)]=raw[pos:pos+n];pos+=n
    require(pos==len(raw) and b'k24' in meta['b'].lower() and bytes.fromhex('aa995566') in meta['e'],'payload')
    row['bit_sha256']=digest(folder/'uma.bit')
    return row

def release(out,tags):
    out.mkdir(exist_ok=True,parents=True)
    manifest={}; rows=[]
    for name in tags:
        folder=BASE/name
        stage=folder/'inputs'
        if not stage.is_dir():
            stage=Path((BASE/(name+'.log')).read_text().splitlines()[0].split(': ')[-1])
        row=verify(folder)
        if (stage/'console.log').is_file():
            log=(stage/'console.log').read_text(errors='replace')
            require('write_bitstream completed successfully' in log and not re.search('^ERROR:|^CRITICAL WARNING:',log,re.M),'review console log '+name)
            with tempfile.TemporaryDirectory() as tmp:
                fresh=Path(tmp);pack(name,fresh)
                for rel in ('cpu.hex','dma_cpu.hex','gpu.hex','expected.json','src/uma_axi.sv','src/kd240.tcl'):
                    require(digest(fresh/rel)==digest(stage/rel),name+' '+rel)
                for p in (fresh/'src/rtl').rglob('*'):
                    if p.is_file():require(digest(p)==digest(stage/p.relative_to(fresh)),str(p))
            for rel in (('expected.json',) if stage == folder/'inputs' else ('uma.bit','uma.hwh','expected.json','route.rpt','timing.rpt','utilization.rpt','drc.rpt')):
                require(digest(stage/rel)==digest(folder/rel),name+' '+rel)
        else:
            require(str(folder) in (BASE/(name+'.log')).read_text().splitlines(),name+' missing build completion')
            with tempfile.TemporaryDirectory() as tmp:
                fresh=Path(tmp)
                pack(name,fresh)
                require(digest(fresh/'expected.json')==digest(folder/'expected.json'),name+' firmware reference')
        require(digest(folder/'expected.json')==digest(ROOT/'results/cal/kd240/expected'/f'{name}.json'),name)
        rows.append(dict(image=name,**row))
        cfg=json.loads((folder/'expected.json').read_text())
        record={'id':cfg['id'],'sha256':{}}
        for ext,rel in [('bit','uma.bit'),('hwh','uma.hwh'),('json','expected.json')]:
            relout='overlays/'+name+'.'+ext
            target=out/relout;target.parent.mkdir(exist_ok=True)
            shutil.copyfile(folder/rel,target)
            record['sha256'][relout]=digest(target)
        manifest[name]=record
        dst=out/'reports'/name;dst.mkdir(exist_ok=True,parents=True)
        for rel in ['timing.rpt','route.rpt','drc.rpt','utilization.rpt' ]:
            shutil.copyfile(folder/rel,dst/rel)
        print(name,row['WNS_ns'],row['WHS_ns'],row['WPWS_ns'],row['LUT'],row['FF'],row['BRAM'],row['DSP'],row['DRC_rules'])
    require(len(set(r['bit_sha256'] for r in rows))==len(rows),'duplicate bitstreams')
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    with (out/'implementation.csv').open('w') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
if __name__=='__main__':release(Path(sys.argv[1]),sys.argv[2:] or list(CASES))
