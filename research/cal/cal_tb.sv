`timescale 1ns/1ps
module cal_tb #(parameter MODE=0, GAP=0, PACE=0);
    localparam bit SPLIT = MODE==2;
    bit clk=0, reset=1;
    wire busy,done,fault;
    always #5 clk=!clk;
    uma_soc #(.CPU_IMAGE("cpu.hex"),.GPU_IMAGE("gpu.hex"),.SPLIT(SPLIT),
              .RESIDENT_SWAP(1),.PORT_GAP(GAP),.DMA_GAP(PACE),.BANK_MODE(MODE==1 ? 2 : 0),.DMA(SPLIT),.BASED_LAUNCH(1)) dut(.*);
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
    reg [31:0] gold[0:262143];
    integer span, halo, final_offset;
    integer cpu_wait=0, gpu_wait=0, joint=0, cpu_mem=0, gpu_mem=0;
    integer resident_gpu=0, resident_wait=0, resident_cpu=0, resident_joint=0;
    wire cpu_req=dut.cpu_valid && !dut.control;
    wire gpu_req=busy && dut.line_valid;
    wire dual=cpu_req && dut.cpu_ready && gpu_req && dut.line_ready;
    wire gpu_block=gpu_req && !dut.line_ready;
    wire cpu_block=cpu_req && !dut.cpu_ready;
    initial begin
        if (!$value$plusargs("S=%d",span) || !$value$plusargs("H=%d",halo) ||
            !$value$plusargs("J=%d",jobs) || !$value$plusargs("P=%d",pitch) ||
            !$value$plusargs("I=%d",inputs) || !$value$plusargs("O=%d",outputs) ||
            !$value$plusargs("R=%d",repeats)) $fatal;
        final_offset=halo+(repeats%2)*span;
        if(jobs*outputs*repeats>262144) $fatal(1,"oracle overflow");
        $readmemh("gold.hex",gold,0,jobs*outputs*repeats-1);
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
    integer prev_launch=0, period=0, shortest=3000001, longest=0, intervals=0;
    always @(posedge clk) if(!reset) begin
        t++;
        if(t>3000000 || fault || dut.dma_status[2] && SPLIT) $fatal(1,"timeout/fault");
        if(first>=0 && last<0) begin
            if(cpu_block) cpu_wait++;
            if(gpu_block) gpu_wait++;
            if(dual) joint++;
            if(cpu_req && dut.cpu_ready) cpu_mem++;
            if(gpu_req && dut.line_ready) gpu_mem++;
            if(busy && (launches-1)%repeats!=0) begin
                if(dma) $fatal(1,"DMA on resident launch");
                resident_gpu++;
                if(gpu_block) resident_wait++;
                if(cpu_block) resident_cpu++;
                if(dual) resident_joint++;
            end
        end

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
                idx=int'(dut.line_addr)+i-span-halo;
                if(int'(dut.memory_line)+i != int'(dut.base_line)*16+
                   ((launches-1)%repeats%2==0 ? span : 0)+halo+idx)
                    $fatal(1,"incorrect store mapping");
                if(idx<0 || idx>=outputs || seen[idx] ||
                   dut.line_wdata[i]!==gold[(launches-1)*outputs+idx])
                    $fatal(1,"bad intermediate GPU output");
                seen[idx]=1;
                stores++;
            end
        end
        if(fire && dut.cpu_write && dut.cpu_addr=='h4000) begin
            if(busy || stores!=launches*outputs) $fatal(1,"premature launch");
            seen=0;
            if(launches%repeats>=2) begin
                intervals++;
                period+=t-prev_launch;
                if(t-prev_launch<shortest) shortest=t-prev_launch;
                if(t-prev_launch>longest) longest=t-prev_launch;
            end
            prev_launch=t;
            launches++;
        end
        if(pending && dut.cpu_rsp) begin
            if(dut.cpu_rdata!==gold[((checked/outputs+1)*repeats-1)*outputs+checked%outputs]) $fatal(1,"wrong host word %0d",checked);
            checked++; pending=0;
        end
        if(fire && !dut.cpu_write && last>=0) begin
            if(pending || checked>=jobs*outputs ||
               dut.cpu_addr!=4*((checked/outputs)*pitch+final_offset+checked%outputs))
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
                $display("PERIOD %0d %0d %0d %0d",period,intervals,intervals ? shortest : 0,longest);
                $display("COUNTERS %0d %0d %0d %0d %0d %0d %0d %0d %0d",cpu_wait,gpu_wait,joint,cpu_mem,gpu_mem,resident_gpu,resident_wait,resident_cpu,resident_joint);
                if(last<0 || checked!=jobs*outputs) $fatal(1,"incomplete");
                $display("RESULT %0d %0d %0d %0d %0d %0d %0d %0d",last-first,t,gpu,transfers,concurrent,moved,writes,checked);
                $finish;
            end
            default:$fatal(1,"CPU checksum");
        endcase
    end
endmodule
