`timescale 1ns/1ps
module benchmark_tb #(parameter MODE=0);
    bit clk=0, reset=1;
    wire busy,done,fault;
    always #5 clk=!clk;
    uma_soc #(.CPU_IMAGE("cpu.hex"), .GPU_IMAGE("gpu.hex"),
              .SPLIT(MODE==1 || MODE==3), .DMA(MODE==3), .BANK_MODE(MODE==4 ? 1 : MODE==5 ? 2 : 0), .CPU_ONLY(MODE==2)) dut(.*);
    wire scalar_fire=dut.cpu_valid && dut.cpu_ready;
    integer first_word,words;
    reg [31:0] expected[0:2047];
    initial begin
        if (!$value$plusargs("FIRST=%d",first_word) || !$value$plusargs("WORDS=%d",words))
            $fatal(1,"missing buffer bounds");
        $readmemh("gold.hex",expected,0,words-1);
        repeat(3) @(negedge clk);
        reset=0;
    end
    // Optional multi-job oracle: every vector word must be written exactly once
    // per launch, including intermediate results that remain device-resident.
    integer versions=0, visible=0, version_idx=-1;
    reg [31:0] versions_gold[0:1023];
    reg [31:0] device_seen=0, host_seen=0;
    initial if ($value$plusargs("VERSIONS=%d", versions)) begin
        if (!$value$plusargs("VISIBLE=%d",visible) || versions<1 || versions>32) $fatal;
        $readmemh("versions.hex",versions_gold,0,32*versions-1);
    end
    wire host_put;
    wire [31:0] host_addr,host_val;
    if(MODE==3)begin
        assign host_put=dut.separate_memories.memory.engine.dma.pop && !dut.separate_memories.memory.to_dev;
        assign host_addr=dut.separate_memories.memory.wa;
        assign host_val=dut.separate_memories.memory.wd;
    end else begin
        assign host_put=dut.cpu_valid && dut.cpu_ready && dut.cpu_write;
        assign host_addr=dut.cpu_addr; assign host_val=dut.cpu_wdata;
    end
    always @(posedge clk) if(versions>0 && !reset)begin
        if(scalar_fire && dut.cpu_write && (dut.cpu_addr=='h4000 || (dut.cpu_addr=='h1ff0 && dut.cpu_wdata==2)))begin
            if(version_idx>=0 && (device_seen!='1 ||
                ((MODE==1 || MODE==3) && (visible!=0 || version_idx==versions-1) && host_seen!='1))) $fatal(1,"missing result version");
            if(dut.cpu_addr=='h4000)begin version_idx++;device_seen=0;host_seen=0;end
        end
        if(busy && dut.line_valid && dut.line_ready && dut.line_write)begin
            for(int i=0;i<16;i++)if(dut.line_mask[i])begin
                integer j;
                j=int'(dut.line_addr)+i-first_word;
                if(j<0 || j>=32 || device_seen[j] ||
                   dut.line_wdata[i]!==versions_gold[32*version_idx+j])$fatal(1,"wrong GPU version");
                device_seen[j]=1;
            end
        end
        if((MODE==1 || MODE==3) && version_idx>=0 && host_put &&
            host_addr>=4*first_word && host_addr<4*(first_word+32))begin
            integer j;j=int'(host_addr/4)-first_word;
            if(host_seen[j] || host_val!==versions_gold[32*version_idx+j])$fatal(1,"wrong host version");
            host_seen[j]=1;
        end
    end
    wire issue;
    wire [15:0] active;
    if (MODE!=2) begin
        assign issue = dut.simt.gpu.warp_running && !dut.simt.gpu.hold && !dut.simt.gpu.Halt;
        assign active = dut.simt.gpu.warp_ready_mask;
    end else begin
        assign issue=0; assign active=0;
    end
    integer cycle=0,start_cycle=-1,stop_cycle=-1,checked=0;
    integer lane_slots=0, enabled_lanes=0, stores=0, enabled_words=0;
    integer gpu_busy_cycles=0;
    integer cpu_denied=0,gpu_denied=0,cpu_copy_words=0;
    integer cpu_lost=0,gpu_lost=0;
    integer dual=0, conflict=0, eligible=0, overlaps=0, polls=0, host=0, launches=0;
    integer read_lines=0, read_words=0, cpu_offered=0, cpu_accepted=0, collisions=0;
    integer dma_h2d=0, dma_d2h=0, detection=0, first_launch=-1, completed_cycle=-1;
    // Observe the useful-work firmware's unique BEQ x21,x22 checksum check.
    integer checksum_cycle=-1, gpu_finish_cycle=-1;
    bit prev_busy=0, status_pending=0;
    integer dma_busy=0, dma_read=0, dma_write=0;
    if(MODE==3) always @(posedge clk) if(!reset && dut.separate_memories.memory.busy) begin
        dma_busy++;
        if(dut.separate_memories.memory.to_dev) dma_h2d++; else dma_d2h++;
        if(dut.separate_memories.memory.engine.dma.read_valid && dut.separate_memories.memory.engine.dma.read_ready) dma_read++;
        if(dut.separate_memories.memory.engine.dma.pop) dma_write++;
    end
    wire [15:0] actual_demand=dut.line_write ? dut.line_mask : dut.line_read_mask;
    bit pending=0;
    wire gpu_req=busy && dut.line_valid;
    wire ram_req=dut.cpu_valid && !dut.control;
    always @(posedge clk) if(!reset) begin
        cycle++;
        if(cycle>3000000 || fault) $fatal(1,"timeout or memory fault");
        if(start_cycle>=0 && stop_cycle<0) begin
            if(prev_busy && !busy) begin completed_cycle=cycle;gpu_finish_cycle=cycle-start_cycle;end
            if(dut.cpu.advance && dut.cpu.BranchE && dut.cpu.PCSrcE &&
               dut.cpu.RS1_E==21 && dut.cpu.RS2_E==22) checksum_cycle=cycle-start_cycle;
            if(status_pending && dut.cpu_rsp && dut.cpu_rdata==2 && completed_cycle>=0) begin
                detection+=cycle-completed_cycle;completed_cycle=-1;
            end
            status_pending=scalar_fire && !dut.cpu_write && dut.cpu_addr=='h4004;
            prev_busy=busy;
            if(ram_req)cpu_offered++;
            if(ram_req && dut.ram_ready)cpu_accepted++;
            if(gpu_req && dut.line_ready && !dut.line_write)begin
                read_lines++;read_words+=$countones(dut.line_read_mask);
            end
            if(scalar_fire && dut.cpu_write && dut.cpu_addr=='h4000 && first_launch<0)first_launch=cycle;
            if(scalar_fire && dut.cpu_write && dut.cpu_addr=='h4000) launches++;
            if(busy && scalar_fire && dut.cpu_addr=='h4004) polls++;
            if(busy && scalar_fire && !dut.control) host++;
            if((MODE==0 || MODE>=4) && ram_req && gpu_req) begin
                overlaps++;
                if(actual_demand[dut.cpu_addr[5:2]])collisions++;
                if(!dut.cpu_rsp && !dut.line_rsp) begin
                    eligible++;
                    if(actual_demand[dut.cpu_addr[5:2]]) conflict++;
                end
                if(dut.ram_ready && dut.line_ready) dual++;
            end
            if(busy) gpu_busy_cycles++;
            if(busy && issue) begin lane_slots+=16; enabled_lanes+=$countones(active); end
            if(gpu_req && dut.line_ready && dut.line_write) begin
                stores++; enabled_words+=$countones(dut.line_mask);
            end
            if(ram_req && !dut.ram_ready) cpu_denied++;
            if(gpu_req && !dut.line_ready) gpu_denied++;
            if(ram_req && gpu_req && (MODE==0 || MODE>=4 || dut.cpu_addr>=32'h2000)) begin
                if(dut.line_ready && !dut.ram_ready) cpu_lost++;
                if(dut.ram_ready && !dut.line_ready) gpu_lost++;
            end
            if(MODE==1 && scalar_fire && dut.cpu_addr>=32'h2000 && dut.cpu_addr<32'h4000)
                cpu_copy_words++;
        end
        if(pending && dut.cpu_rsp) begin
            if(dut.cpu_rdata !== expected[checked])
                $fatal(1,"output %0d expected %0d observed %0d",checked,expected[checked],dut.cpu_rdata);
            checked++;pending=0;
        end
        if(scalar_fire && stop_cycle>=0 && !dut.cpu_write) begin
            if(dut.cpu_addr !== (first_word+checked)*4 || pending || checked>=words)
                $fatal(1,"unexpected readback address");
            pending=1;
        end
        if(scalar_fire && dut.cpu_write && dut.cpu_addr=='h1ff0) begin
            case(dut.cpu_wdata)
                1:start_cycle=cycle;
                2:stop_cycle=cycle;
                3:begin
                    if(checked!=words || start_cycle<0 || stop_cycle<=start_cycle) $fatal(1,"incomplete");
                    $display("BENCH %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",stop_cycle-start_cycle,
                         checked,enabled_lanes,lane_slots,gpu_busy_cycles,enabled_words,stores,cpu_denied,gpu_denied,cpu_lost,gpu_lost,cpu_copy_words);
                    $display("STUDY %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",dual,conflict,eligible,overlaps,polls,host,launches,dma_busy,dma_read,dma_write);
                    $display("DETAIL %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",start_cycle,first_launch<0 ? -1 : first_launch-start_cycle,detection,cycle-stop_cycle,read_lines,read_words,cpu_offered,cpu_accepted,collisions,dma_h2d,dma_d2h);
                    $display("TASKS %0d %0d",checksum_cycle,gpu_finish_cycle);
                    $finish;
                end
                default:$fatal(1,"invalid marker");
            endcase
        end
    end
endmodule
