// Replay queued, timestamped read streams. Stalls delay consumption of a
// scheduled request without changing any later arrival time or payload.
module controller_traffic_tb #(parameter MODE=0, N=256);
    bit clk=0,reset=1; always #5 clk=!clk;
    reg cpu_valid=0,cpu_write=0,gpu_valid=0,gpu_write=0;
    reg [31:0] cpu_addr,cpu_wdata,gpu_wdata[0:15];
    reg [15:0] gpu_addr,gpu_mask;
    wire cpu_ready,gpu_ready,cpu_rsp,gpu_rsp,fault;
    wire [31:0] cpu_rdata,gpu_rdata[0:15];
    shared_sram #(.BANK_MODE(MODE)) dut(.*);
    integer period,pattern,seed,width,host_jobs;
    integer tick=0,c=0,g=0,both=0,dual=0,denied_c=0,denied_g=0,cwait=0,gwait=0,maxc=0,maxg=0;
    integer addr_c,addr_g,bank;
    bit cf,gf;
    function automatic int scramble(input int x);
        x=x^(x<<13); x=x^(x>>17); return x^(x<<5);
    endfunction
    initial begin
        if(!$value$plusargs("PERIOD=%d",period) || !$value$plusargs("PATTERN=%d",pattern) ||
           !$value$plusargs("WIDTH=%d",width) || !$value$plusargs("SEED=%d",seed)) $fatal;
        host_jobs=2*N/period;
        repeat(2) @(negedge clk); reset=0;
        // Initialize each word with its absolute word index for both read oracles.
        gpu_write=1;gpu_mask='1;
        for(int row=0;row<256;row++) begin
            gpu_valid=1;gpu_addr=row*16;
            for(int i=0;i<16;i++) gpu_wdata[i]=gpu_addr+i;
            do @(posedge clk);while(!gpu_ready);
            @(negedge clk); gpu_valid=0; @(negedge clk);
        end
        gpu_write=0;gpu_mask=(32'd1<<width)-1;
        while(c<host_jobs || g<N)begin
            cpu_valid=c<host_jobs && tick>=period*c;
            gpu_valid=g<N && tick>=2*g;
            case(pattern)
                0:bank=0; 1:bank=15; 2:bank=c%16; default:bank=scramble(seed+c*32'h9e3779b9)&15;
            endcase
            addr_c=(c%256)*16+bank; addr_g=(g%256)*16;
            cpu_addr=addr_c*4;gpu_addr=addr_g;
            @(posedge clk);
            cf=cpu_valid && cpu_ready;gf=gpu_valid && gpu_ready;
            if(cf && gf && (MODE!=2 || gpu_mask[bank]))$fatal(1,"illegal co-grant");
            if(cpu_valid && gpu_valid)both++;
            if(cf && gf)dual++;
            if(cpu_valid && !cf) begin denied_c++; cwait++;end else cwait=0;
            if(gpu_valid && !gf) begin denied_g++; gwait++;end else gwait=0;
            if(cwait>maxc) maxc=cwait;
            if(gwait>maxg) maxg=gwait;
            @(negedge clk);
            if(cpu_rsp!==cf || gpu_rsp!==gf || fault)$fatal(1,"response");
            if(cf && cpu_rdata!==addr_c)$fatal(1,"cpu value");
            if(gf)for(int i=0;i<width;i++)if(gpu_rdata[i]!==addr_g+i)$fatal(1,"gpu value");
            if(cf)c++;
            if(gf)g++;
            tick++;
            if(tick>4*(N+host_jobs))$fatal(1,"timeout");
        end
        $display("TRAFFIC %0d %0d %0d %0d %0d %0d %0d %0d %0d",tick,c,g,both,dual,denied_c,denied_g,maxc,maxg);
        $finish;
    end
endmodule
