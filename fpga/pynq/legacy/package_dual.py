"""Add the one-load dashboard to the existing board notebook, preserving research cells."""
import hashlib,json,shutil,sys
from pathlib import Path
from xml.etree import ElementTree as ET

here=Path(__file__).resolve().parent
dest=Path(sys.argv[1])
src=Path(sys.argv[2])
nb=json.loads((dest/'original.ipynb').read_text())
cells=nb['cells']
assert 'from live_fir import launch' in ''.join(cells[1]['source'])
cells[0]['source']='# KD240 · When does DMA win?\n\nRun the first code cell once. Choose **26** or **27 launches** to test the crossover, or press **Auto play** to alternate every two seconds.'
cells[1].update(source="""# Start the live experiment
if 'dashboard' in globals() and hasattr(dashboard, 'stop'):
    dashboard.stop()
from dual_fir import launch
dashboard = launch()""",outputs=[],execution_count=None)
cells[2]['source']="""**One load, fresh results.** Both RISC-V and GPU systems stay on the FPGA. Each selection starts a new four-job FIR batch on each design in turn. A register selects the 26- or 27-launch firmware before execution. The other design remains in reset. The two bars keep the latest actual results, and the arrow marks the selected row. Choose **Run again** to repeat the current setting. Use the job menu to inspect one output trace without running another batch.

**Read the lead.** The left side favors overlapping DMA. The right side favors Global UMA. The winner uses fewer cycles between the two firmware timing markers. Each launch includes the concurrent CPU checksum. The GPU percentage measures busy time, and overlap is the share of DMA cycles concurrent with the GPU. All 512 final words per design must match the reference. The traces coincide when they agree.

**Timing and controls.** The status line includes board-side execution and output reads for both systems. It excludes browser rendering and network delays. Pause Auto play to save both latest readings. The original research sections below load separate overlays. Run this first cell again after using them."""
cells[3]['source']='## Standalone hardware measurements\n\nThese sections reproduce the original separate builds at 100 MHz and restore single-launch UMA at the end. The live demo above uses one combined build.'
for i in (5,9,11,17):
    code=''.join(cells[i]['source']).splitlines()
    code[1:1]=["if 'dashboard' in globals() and hasattr(dashboard, 'stop'):",'    dashboard.stop()']
    cells[i]['source']='\n'.join(code)
for i,c in enumerate(cells):
    if c['cell_type']=='code':
        assert cells[i+1]['cell_type']=='markdown'
        compile(''.join(c['source']),'cell','exec')
(dest/'FIR_Comparison.ipynb').write_text(json.dumps(nb,indent=2))
shutil.copyfile(here/'dual_fir.py',dest/'dual_fir.py')
tree=ET.parse(src/'uma.hwh')
for idx,name in enumerate(['uma_0','dma_0']):
    item=tree.find(f".//MEMRANGE[@INSTANCE='{name}']")
    base=0xa0000000+4096*idx
    assert int(item.get('BASEVALUE'),0)==base and int(item.get('HIGHVALUE'),0)==base+4095
    assert tree.find(f".//MODULE[@INSTANCE='{name}']//PORT[@NAME='s_axi_aclk']").get('CLKFREQUENCY')=='99999001'
assert 'All user specified timing constraints are met.' in (src/'timing.rpt').read_text()
for suffix in ['bit','hwh']:
    shutil.copyfile(src/('uma.'+suffix),dest/('dual.'+suffix))
files=['dual.bit','dual.hwh','gold.hex','cross_manifest.json']
(dest/'dual_hashes.json').write_text(json.dumps({f:hashlib.sha256((dest/f).read_bytes()).hexdigest() for f in files},indent=2))
