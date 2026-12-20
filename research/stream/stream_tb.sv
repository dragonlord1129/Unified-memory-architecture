`timescale 1ns/1ps
module stream_tb #(parameter bit SPLIT=0);
    bit clk=0, reset=1;
    wire busy,done,fault;
    always #5 clk=!clk;
    uma_soc #(.CPU_IMAGE("cpu.hex"),.GPU_IMAGE("gpu.hex"),.SPLIT(SPLIT),
              .DMA(SPLIT),.BASED_LAUNCH(1)) dut(.*);
    wire dma, h2d, put, get;
    wire [31:0] dev_byte;
    if (SPLIT) begin
        assign dma=dut.separate_memories.memory.busy;
        assign h2d=dut.separate_memories.memory.to_dev;
        assign put=dut.separate_memories.memory.engine.dma.pop;
        assign get=dut.separate_memories.memory.engine.dma.read_valid &&
                   dut.separate_memories.memory.engine.dma.read_ready;
        assign dev_byte=h2d ? dut.separate_memories.memory.wa : dut.separate_memories.memory.ra;
    end else assign {dma,h2d,put,get,dev_byte}='0;
    integer jobs, pitch, inputs, outputs, repeats;
    reg [31:0] gold[0:2047];
    initial begin
        if (!$value$plusargs("J=%d",jobs) || !$value$plusargs("P=%d",pitch) ||
            !$value$plusargs("I=%d",inputs) || !$value$plusargs("O=%d",outputs) ||
            !$value$plusargs("R=%d",repeats)) $fatal;
        $readmemh("gold.hex",gold,0,jobs*outputs-1);
        repeat(3) @(negedge clk);
        reset=0;
    end
    integer t=0,first=-1,last=-1,checked=0,launches=0,reads=0,writes=0;
    integer concurrent=0, moved=0, gpu=0, transfers=0, stores=0;
    bit pending=0;
    bit [2047:0] seen=0;
    integer uploaded=0, downloaded=0;
    wire fire=dut.cpu_valid && dut.cpu_ready;
    wire [2:0] state={dma && !h2d,dma && h2d,busy};
    reg [2:0] prior=0;
    always @(posedge clk) if(!reset) begin
        t++;
        if(t>3000000 || fault || dut.dma_status[2] && SPLIT) $fatal(1,"timeout/fault");
        if(state!=prior) $display("EDGE %0d %0d",t-first,state);
        prior=state;
        if(dma && get) reads++;
        if(dma && put) begin
            writes++;
            if(h2d) uploaded++; else downloaded++;
        end
        if(dma) transfers++;
        if(busy) gpu++;
        if(busy && dma) begin
            concurrent++;
            if(h2d ? put : get) begin
                moved++;
                if(dev_byte/4 >= int'(dut.base_line)*16 &&
                   dev_byte/4 < int'(dut.base_line)*16+pitch) $fatal(1,"buffer conflict");
            end
        end
        if(busy && dut.line_valid && dut.line_ready && dut.line_write) begin
            for(int i=0;i<16;i++) if(dut.line_mask[i]) begin
                integer idx;
                idx=int'(dut.line_addr)+i-inputs;
                if(idx<0 || idx>=outputs || seen[idx] ||
                   dut.line_wdata[i]!==gold[((launches-1)/repeats)*outputs+idx])
                    $fatal(1,"bad intermediate GPU output");
                seen[idx]=1;
                stores++;
            end
        end
        if(fire && dut.cpu_write && dut.cpu_addr=='h4000) begin
            if(busy || stores!=launches*outputs) $fatal(1,"premature launch");
            seen=0;
            launches++;
        end
        if(pending && dut.cpu_rsp) begin
            if(dut.cpu_rdata!==gold[checked]) $fatal(1,"wrong host word %0d",checked);
            checked++; pending=0;
        end
        if(fire && !dut.cpu_write && last>=0) begin
            if(pending || checked>=jobs*outputs ||
               dut.cpu_addr!=4*((checked/outputs)*pitch+inputs+checked%outputs))
                $fatal(1,"readback order");
            pending=1;
        end
        if(fire && dut.cpu_write && dut.cpu_addr=='h1ff0) case(dut.cpu_wdata)
            1:first=t;
            2:begin
                if(busy || dma || first<0 || launches!=jobs*repeats ||
                   stores!=launches*outputs || reads!=writes ||
                   uploaded!=(SPLIT ? jobs*inputs : 0) ||
                   downloaded!=(SPLIT ? jobs*outputs : 0)) $fatal(1,"batch counts");
                last=t;
            end
            3:begin
                if(last<0 || checked!=jobs*outputs) $fatal(1,"incomplete");
                $display("RESULT %0d %0d %0d %0d %0d %0d %0d %0d",last-first,t,gpu,transfers,concurrent,moved,writes,checked);
                $finish;
            end
            default:$fatal(1,"CPU checksum");
        endcase
    end
endmodule
