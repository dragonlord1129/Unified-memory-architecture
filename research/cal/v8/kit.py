"""Check implementation, AXI preflight and source identity before packaging the three PYNQ images."""
from overlay import *
from release import verify,digest
import re,tempfile
B=ROOT/'build/v8'
R=ROOT/'results/cal/v8'
tags=('cal12','cross3_67','cross68_69')
def kit():
    dest=B/'board'
    dest.mkdir(exist_ok=True)
    manifest={}
    rows=[]
    for name in tags:
        d=B/name
        info=verify(d)
        print(name,info)
        rows.append(dict(image=name,**info))
        log=(d/'console.log').read_text()
        assert 'write_bitstream completed successfully' in log and not re.search('^ERROR:|^CRITICAL WARNING:',log,re.M)
        with tempfile.TemporaryDirectory() as t:
            tmp=Path(t)
            prepare(name,tmp)
            for f in tmp.rglob('*'):
                if f.is_file():
                    assert digest(f)==digest(d/'inputs'/f.relative_to(tmp)),f
            assert digest(d/'design.json')==digest(tmp/'design.json')
        cfg=json.loads((d/'expected.json').read_text())
        assert {**cfg,'records':{}}==json.loads((d/'design.json').read_text())
        check={}
        for split in range(2):
            for s,c,t in re.findall(r'CAL_AXI_PASS split= *([01]) bank= *([0-9]+) cycles= *([0-9]+)',(d/f'axi-{split}.log').read_text()):
                check[s+'-'+c]=int(t)
        assert len(check)==4 and check=={k:v['stats'][0] for k,v in cfg['records'].items()}
        target=R/'routed'/name
        target.mkdir(exist_ok=True,parents=True)
        (target/'axi.json').write_text(json.dumps(check,indent=2))
        for f in ('timing.rpt','route.rpt','utilization.rpt','drc.rpt','expected.json'):
            shutil.copyfile(d/f,target/f)
        manifest[name]={}
        for ext,src in [('bit','uma.bit'),('hwh','uma.hwh'),('json','expected.json')]:
            filename=name+'.'+ext
            shutil.copyfile(d/src,dest/filename)
            manifest[name][filename]=digest(dest/filename)
    with (R/'implementation.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (dest/'manifest.json').write_text(json.dumps(manifest,indent=2))
    shutil.copyfile(dest/'manifest.json',R/'manifest.json')
    notebook(dest,manifest)
def notebook(dest,manifest):
    cells=[]
    def add(text,code=False):
        c=dict(id='cross-'+str(len(cells)),cell_type='code' if code else 'markdown',source=text.strip().splitlines(True),metadata={})
        if code:
            compile(text,'cell','exec')
            c.update(execution_count=None,outputs=[])
        cells.append(c)
    add('''# KD240 | Equalized DMA return addresses · centered difference
Four 80-word jobs per batch, two checksum blocks per launch. Compare precise sharing with split DMA under alternating priority. Grant spacing is four cycles and DMA read spacing is two.

**Run all cells on the KD240 to replace the active FPGA configuration.** Each execution writes a fresh capture. The final table uses the measured batches at 1, 2 and 3 launches to predict the gap at 67, 68 and 69.''')
    add('DATA_DIR = None  # Optional path to the directory with manifest.json',True)
    verify_code=(CAL/'kd240/verify.py').read_text().split('def main():')[0].replace('range(512)','range(320)')
    board=(CAL/'v5/board.py').read_text().replace('512*len(data)','320*len(data)').replace('KD240_Phase_v5','KD240_Control_v8')
    add('images = '+repr(manifest)+'\n'+verify_code+'\n'+board,True)
    add('''## Hardware checks
Each image runs four commands in 30 shuffled rounds. Each batch must advance its sequence number and match all 13 status and counter values and all 320 output words.''')
    add("""results=root/('capture_'+str(time.time_ns()))
results.mkdir()
print('Capture directory',results.name)
observed={tag:run_image(tag) for tag in images}""",True)
    add('## Measured crossover with equalized return addresses')
    with (R.parent/'v6/capture/gaps.csv').open() as f:
        original={int(a['launches']):[int(a['adjacent_gap']),int(a['measured_gap'])] for a in csv.DictReader(f)}
    add('original = '+repr(original)+'  # Archived original KD240 firmware, not part of this run.',True)
    add((HERE/'report.py').read_text(),True)
    add('## Calibration and measured cycles')
    add("""print('Launches      Shared       DMA      DMA minus shared')
for count in (1,2,3,67,68,69):
    print(f'{count:8}  {times[count,0]:10,}  {times[count,1]:8,}  {gap(count):+10,}')""",True)
    nb=dict(nbformat=4,nbformat_minor=5,metadata=dict(kernelspec=dict(name='python3',display_name='Python 3',language='python')),cells=cells)
    (dest/'KD240_Control_v8.ipynb').write_text(json.dumps(nb,indent=1))
    shutil.copy2(dest/'KD240_Control_v8.ipynb',R/'KD240_Control_v8.ipynb')
    (dest/'README.txt').write_text((HERE/'board.txt').read_text())
    shutil.make_archive(str(B/'KD240_Control_v8'),'zip',dest)
if __name__=='__main__':kit()
