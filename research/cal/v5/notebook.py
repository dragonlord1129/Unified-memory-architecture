from overlay import *
from release import verify,digest
import tempfile, re
from textwrap import dedent
def package(tags):
    root=ROOT/'build/v5/board'
    root.mkdir(exist_ok=True)
    out=ROOT/'build/v5/rebuilt_reports'
    out.mkdir(parents=True,exist_ok=True)
    manifests={};rows=[]
    for tag in tags:
        new=tag in ('matrix','image')
        d=ROOT/('build/v5' if new else 'build/revalidation')/tag
        info=verify(d)
        if new:
            stage=Path((d/'stage').read_text().strip())
            if not stage.is_dir():
                stage=d/'inputs' if (d/'inputs').exists() else d/'regenerated'
                assert stage.is_dir()
            with tempfile.TemporaryDirectory() as tmp:
                fresh=Path(tmp)
                prepare(tag,fresh)
                assert digest(fresh/'design.json')==digest(d/'design.json')
                if stage.name=='regenerated':
                    print(tag,'original temporary project expired; comparing regenerated inputs and archived AXI checks')
                for file in fresh.rglob('*'):
                    if file.is_file():
                        assert digest(file)==digest(stage/file.relative_to(fresh)),file
                        if (d/'checked_stage').exists() and Path((d/'checked_stage').read_text().strip()).is_dir():
                            assert digest(file)==digest(Path((d/'checked_stage').read_text().strip())/file.relative_to(fresh))
            log=(d/'console.log').read_text()
            assert 'write_bitstream completed successfully' in log and not re.search('^ERROR:|^CRITICAL WARNING:',log,re.M)
            expected=json.loads((d/'expected.json').read_text())
            passes={}
            for split in (0,1):
                for s,c,t in re.findall(r'CAL_AXI_PASS split= *([01]) bank= *([0-9]+) cycles= *([0-9]+)',(d/f'axi-{split}.log').read_text()):
                    passes[s+'-'+c]=int(t)
            assert passes=={k:v['stats'][0] for k,v in expected['records'].items()}
            dest=out/'routed'/tag;dest.mkdir(exist_ok=True,parents=True)
            for f in ['expected.json','timing.rpt','utilization.rpt','drc.rpt','route.rpt']:shutil.copyfile(d/f,dest/f)
            (dest/'axi.json').write_text(json.dumps(passes,indent=2))
        rows.append(dict(image=tag,**info))
        manifests[tag]={}
        for kind,path in [('bit','uma.bit'),('hwh','uma.hwh'),('json','expected.json')]:
            f=tag+'.'+kind
            shutil.copyfile(d/path,root/f);manifests[tag][f]=digest(root/f)
    with (out/'implementation.csv').open('w',newline='') as fp:
        wr=csv.DictWriter(fp,list(rows[0]));wr.writeheader();wr.writerows(rows)
    cells=[]
    def cell(kind,text):
        c=dict(cell_type=kind,id=f'phase-{len(cells)}',metadata={},source=dedent(text).strip().splitlines(True) if kind=="code" else [a.lstrip() if a.strip() else "\n" for a in text.strip().splitlines(True)])
        if kind=="code":compile("".join(c["source"]),"cell","exec")
        if kind=='code':c.update(outputs=[],execution_count=None)
        cells.append(c)
    def md(t):cell('markdown',t)
    def code(t):cell('code',t)
    md("""# KD240 • Memory selection and CPU priority
    Run this notebook from the unpacked directory on PYNQ. Running it replaces the active PL configuration. Close other FPGA clients first. All timings are on-chip marker cycles. The notebook reads every output word and 13 counters per batch. Each execution creates a new capture directory.

    **G** grants a single shared request. **P** permits disjoint simultaneous bank grants. **D** copies to private memory. Priority applies only to shared conflicts. The same DMA system serves as the control for both policies.""")
    md("""## Full hardware validation
    Each condition runs in 30 shuffled rounds. Leave RUN_ALL enabled for the entire kit.
    Set it to False for just the sharpening image when available.""")
    code('RUN_ALL = True\nDATA_DIR = None  # Optional absolute path to the unpacked notebook directory')
    code('images = '+repr(manifests)+'\n'+(CAL/'kd240/verify.py').read_text().split('def main():')[0]+'\n'+(HERE/'board.py').read_text())
    md("""## Physical runs
    Each round shuffles the bank and policy commands using a reproducible seed. A mismatched counter, image identifier, clock, result or batch number stops execution.""")
    code("""
    results=root/('capture_'+str(time.time_ns()))
    results.mkdir()
    chosen=list(images) if RUN_ALL or 'image' not in images else ['image']
    observed={tag:run_image(tag) for tag in chosen}
    print('Capture directory',results.name)""")
    md("""## Measured crossovers
    Positive DMA minus shared gaps favor sharing. Every row is one distinct test, repeated 30 times.""")
    code("""
    rows=[]
    for tag,values in observed.items():
        cfg=json.loads((root/(tag+'.json')).read_text())
        for (split,cmd),stats in sorted(values.items()):
            if split:continue
            r=cfg['records']['0-'+str(cmd)]['reuse']
            dma=values[1,cmd&63][0]
            rows.append([tag,r,'CPU first' if cmd&64 else 'Alternating','Global' if cmd&128 else 'Precise',stats[0],dma,dma-stats[0],('DMA' if dma<stats[0] else 'Shared' if dma>stats[0] else 'Tie')])
    headers=['Workload','R','Priority','Sharing','Shared cycles','DMA cycles','Gap','Faster']
    with (results/'gaps.csv').open('w',newline='') as f:
        w=csv.writer(f); w.writerow(headers);w.writerows(rows)
    display(HTML('<table><tr>'+''.join('<th>'+v+'</th>' for v in headers)+'</tr>'+''.join('<tr>'+''.join('<td>'+str(v)+'</td>' for v in row)+'</tr>' for row in rows)+'</table>'))
    for row in rows:print(*row)""")
    if 'fir_long' in tags:
        md("""## Does one launch interval select the wrong design?
        Use the two calibration commands on the FIR image to predict the separate 13-launch test. The full period is two launches.""")
        code("""
        for split,arch in (enumerate(["Precise","DMA"]) if "fir_cal" in observed else []):
            cal=observed['fir_cal']
            one=cal[split,26][0]+10*cal[split,26][7]
            full=cal[split,26][0]+5*cal[split,27][7]
            actual=observed['fir_long'][split,26][0]
            print(arch,'one-step',one,'two-phase',full,'measured',actual)
            require(full==actual,'FIR mismatch')""")
    code("""
    import shutil
    from IPython.display import FileLink
    bundle=shutil.make_archive(str(results), 'zip',str(results))
    print('Verified',sum(len(v) for v in observed.values())*30,'batches. Saved',bundle)
    display(FileLink(Path(bundle).name))""")
    nb=dict(cells=cells,metadata={'kernelspec':{'name':'python3','display_name':'Python 3','language':'python'}},nbformat=4,nbformat_minor=5)
    (root/'KD240_Phase.ipynb').write_text(json.dumps(nb,indent=1))
    (root/'manifest.json').write_text(json.dumps(manifests,indent=1))
if __name__=='__main__':package(sys.argv[1:])
