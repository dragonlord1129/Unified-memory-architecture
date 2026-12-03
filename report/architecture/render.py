"""Render the guide's SVG figures with Graphviz. Run with python3 render.py."""
from pathlib import Path
from html import escape
import subprocess

OUT = Path(__file__).resolve().parent
COLORS = {"i":"#fff0ae", "o":"#ffd3d2", "m":"#dcebf8", "b":"#eef1f3"}
# Each row is ID | role | visible label | optional signal width.
# Each edge is source > destination | optional label.
def draw(name, nodes, edges):
    lines = ['digraph G {', 'graph [rankdir=LR, bgcolor="white", pad=.18, nodesep=.21, ranksep=.37];',
             'node [shape=box, style="rounded,filled", color="#536a7b", fontname="DejaVu Sans", margin=".13,.09"];',
             'edge [color="#536a7b", arrowsize=.65, fontsize=9, fontname="DejaVu Sans"];']
    for node in nodes.split(";"):
        key, role, label, *width = node.split("|")
        title = escape(label).replace("~", "<BR/>")
        bits = '<BR/><FONT POINT-SIZE="10" COLOR="#17602c">'+escape(width[0])+'</FONT>' if width else ""
        lines.append(f'{key} [fillcolor="{COLORS[role]}", label=<{title}{bits}>];')
    for edge in edges.split(";"):
        path, *label = edge.split("|")
        lines.append(path.replace(">", " -> ") + (f' [label="{label[0]}"]' if label else "") + ";")
    subprocess.run(["dot","-Tsvg","-o",str(OUT/(name+".svg"))],input="\n".join(lines+["}"]),text=True,check=True)

draw("boundary","a|i|clk|1 bit;b|i|reset|1 bit;s|b|uma_soc;c|o|busy|1 bit;d|o|done|1 bit;e|o|fault|1 bit","a>s;b>s;s>c;s>d;s>e")
draw("map","f|i|CPU instruction ROM;g|i|GPU instruction ROM;c|b|pipeline_top;m|m|MMIO decode;t|b|Launch controller;p|b|gpu_top;a|m|SRAM arbiter;r|o|16 shared banks","f>c;g>p;c>m;m>t|control;m>a|scalar word;t>p|run;p>a|masked line;a>r")
draw("job","a|i|CPU stores A and B;z|m|CPU fills C with −2;s|b|Store 1 to START;g|m|GPU reads A and B;w|m|GPU writes C;q|o|CPU reads C~after DONE","a>z>s>g>w>q")
draw("address","a|i|CPU byte address|32 bits;b|b|Decode address;r|o|Shared data SRAM~0x0000–0x3FFF;s|o|START~0x4000;t|o|STATUS~0x4004","a>b;b>r;b>s;b>t")
draw("cpu","a|i|Instruction ROM|32-bit instruction;f|b|Fetch~PC and PC + 4;d|b|Decode~registers + immediate;e|b|Execute~ALU and branch;m|b|Memory~wait for response;w|o|Writeback~selected result|32 bits","a>f>d>e>m>w")
draw("forward","r|i|Decoded operand;m|i|Memory-stage result;w|i|Writeback result;h|m|Register-ID matches;u|b|Forwarding mux;a|o|Execute operand|32 bits","r>u;m>u;w>u;h>u;u>a")
draw("load","a|i|Load reaches MEM;b|m|Hold request~until ready;c|b|Accept once~set issued;d|m|Response arrives~capture load_value;e|o|Next advance~forward captured word","a>b>c>d>e")
draw("launch","a|i|Idle~busy=0, done=0;b|b|Running~busy=1, done=0;c|o|Complete~busy=0, done=1","a>b|START accepted;b>c|all warps finished;c>b|next START")
draw("warp","a|i|Four warp contexts~PC, stall, finished, mask;b|b|RUN current warp;c|m|Advance or redirect PC;s|m|SWITCH to next runnable;d|o|GPU done~all four finished","a>b;b>c|arithmetic or branch;c>b;b>s|memory issue or HALT;s>b|runnable found;s>d|all halted")
draw("gpu","p|i|Current warp PC|16 bits;r|b|Instruction ROM;d|b|Decode instruction|32 bits;g|m|Warp register operands|16 lanes × 16 bits;a|b|SIMT ALU;w|o|Masked register write;m|o|Lane addresses to~memory scheduler","p>r>d>g>a;a>w;a>m")
draw("registers","w|i|Warp ID|2 bits;r|i|Register number|4 bits;l|i|Lane number~0 through 15;f|b|reg_file_simt;z|o|r0 reads zero;t|o|r15 reads lane ID;v|o|r1–r14 read storage|16 bits per lane","w>f;r>f;l>f;f>z;f>t;f>v")
draw("width","a|i|A[0] in SRAM~0xFFFFFFFF|32 bits;b|b|Load low half~0xFFFF|16 bits;c|m|Add B[0] = 1~wrap to 0x0000|16 bits;d|o|Store zero-extended~0x00000000|32 bits","a>b>c>d")
draw("coalesce","a|i|Active lanes and~word addresses;b|b|Choose first~unserved lane;c|m|Group lanes with~same line address;d|b|Load line or~pack masked store;e|m|Wait for accept~and response;f|o|Wake warp after~all groups complete","a>b>c>d>e;e>b|more groups;e>f|finished")
draw("line","a|i|Example active lanes~0, 1, 2, 3;b|m|Word addresses~32, 34, 47, 48;c|b|Line base 32~offsets 0, 2, 15;d|b|Line base 48~offset 0;e|o|Store mask~0x8005|16 bits;f|o|Store mask~0x0001|16 bits","a>b;b>c;b>d;c>e;d>f")
draw("banks","a|i|CPU byte address~0x008C;b|m|Word index 35~divide by 4;c|b|Bank = 35 mod 16~bank 3;d|b|Row = floor(35 / 16)~row 2;e|o|C[3] in bank 3, row 2|32 bits","a>b;b>c;b>d;c>e;d>e")
draw("arbiter","c|i|CPU word request;g|i|GPU line request;a|b|Arbitrate when~no response pending;s|m|CPU grant~select one bank;l|m|GPU grant~select one row;r|o|Response to~winning client","c>a;g>a;a>s;a>l;s>r;l>r")
draw("memoryfsm","i|i|IDLE;q|m|REQ_CHECK~capture queue entry;r|b|REQ~select line;p|m|PACK~steer store data;w|m|WAIT~ready handshake;c|m|CAPTURE~response;d|o|DONE~notify scheduler","i>q>r;r>p|store;p>w;r>w|load;w>c;c>r|next check;r>d|no lanes left")
draw("modes","c|i|CPU initializes~host-visible inputs;s|b|Scalar CPU;u|b|UMA CPU + GPU;p|b|Split CPU + GPU;a|o|Compute locally~16 KiB CPU SRAM;b|o|Compute in place~16 KiB shared SRAM;d|o|Copy in, run, copy out~8 + 8 KiB SRAM","c>s;c>u;c>p;s>a;u>b;p>d")
draw("checks","a|i|Software oracle;b|i|CPU readback~address and data;s|b|Compare expected~word and location;y|o|Matching result~advance checker;n|o|Mismatch~fail simulation","a>s;b>s;s>y;s>n")
draw("measure","a|i|CPU initializes;b|b|Start marker accepted;c|m|Copy in if split~launch and poll;d|m|Result available~copy out if split;e|b|Stop marker accepted;f|o|Readback verification","a>b>c>d>e>f")
