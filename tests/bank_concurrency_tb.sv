// Compare accepted operations to a scalar reference array. Drive on falling edges.
module bank_concurrency_tb #(parameter WORDS=4096, MODE=2);
    reg clk=0,reset=1,cpu_valid=0,cpu_write=0,gpu_valid=0,gpu_write=0;
    always #5 clk=!clk;
    reg [31:0] cpu_addr,cpu_wdata,gpu_wdata[0:15];
    reg [15:0] gpu_addr,gpu_mask;
    wire cpu_ready,gpu_ready,cpu_rsp,gpu_rsp,fault;
    wire [31:0] cpu_rdata,gpu_rdata[0:15];
    shared_sram #(.WORDS(WORDS),.BANK_MODE(MODE)) dut(.*);
    reg [31:0] model[0:WORDS-1];
    integer rng,seed,dual=0,contention=0;
    function automatic integer random_value();
        rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);
        return rng;
    endfunction
    task automatic pair(input bit c,g);
        bit cf,gf;
        logic [15:0] demand;
        logic [31:0] expected_cpu, expected_gpu[0:15];
        cpu_valid=c;gpu_valid=g;
        demand=(!gpu_write && MODE==1) ? '1 : gpu_mask;
        while(cpu_valid || gpu_valid) begin
            @(posedge clk);
            cf=cpu_valid && cpu_ready;gf=gpu_valid && gpu_ready;
            if(cpu_valid && gpu_valid && !(cpu_rsp || gpu_rsp)) begin
                if(demand[cpu_addr[5:2]]) begin
                    if(cf==gf) $fatal(1,"collision or no progress");
                    contention++;
                end else if(!(cf && gf)) $fatal(1,"missed disjoint grant");
            end
            if(cf && gf) dual++;
            if(cf) begin
                expected_cpu=model[cpu_addr/4];
                if(cpu_write) model[cpu_addr/4]=cpu_wdata;
            end
            if(gf) for(int i=0;i<16;i++) if(demand[i]) begin
                expected_gpu[i]=model[gpu_addr+i];
                if(gpu_write)model[gpu_addr+i]=gpu_wdata[i];
            end
            @(negedge clk);
            if(cpu_rsp!==cf || gpu_rsp!==gf || fault) $fatal(1,"response routing");
            if(cf && !cpu_write && cpu_rdata!==expected_cpu) $fatal(1,"CPU data");
            if(gf && !gpu_write) for(int i=0;i<16;i++)
                if(demand[i] && gpu_rdata[i]!==expected_gpu[i]) $fatal(1,"GPU data");
            if(cf)cpu_valid=0;
            if(gf)gpu_valid=0;
        end
    endtask
    initial begin
        if(!$value$plusargs("SEED=%d",seed))seed=1729;
        rng=seed;
        repeat(2)@(negedge clk);reset=0;
        gpu_write=1;gpu_mask='1;
        for(int row=0;row<WORDS/16;row++)begin
            gpu_addr=row*16;for(int i=0;i<16;i++)gpu_wdata[i]=random_value();
            pair(0,1);
        end
        // One persistent conflict. Both clients hold identical, legal reads.
        // Responses bubble for one cycle. The exclusive winner must alternate.
        cpu_write=0;gpu_write=0;gpu_mask='1;cpu_addr=0;gpu_addr=0;
        cpu_valid=1;gpu_valid=1;
        begin
            bit last_cpu,first;
            first=1;
            repeat(64) begin
                @(posedge clk);
                if(!cpu_rsp && !gpu_rsp)begin
                    if(cpu_ready==gpu_ready || (!first && last_cpu==cpu_ready))
                        $fatal(1,"persistent conflict fairness");
                    first=0;last_cpu=cpu_ready;
                end
                @(negedge clk);
            end
        end
        cpu_valid=0;gpu_valid=0;
        for(int m=0;m<5;m++)begin
            case(m)
              0:gpu_mask=0; 1:gpu_mask=1; 2:gpu_mask=16'haaaa;
              3:gpu_mask=16'h5555; 4:gpu_mask='1;
            endcase
            for(int kind=0;kind<4;kind++)begin
                cpu_write=kind[0];gpu_write=kind[1];cpu_addr=0;gpu_addr=0;
                cpu_wdata=32'hfacade;pair(1,1);
                gpu_addr=16;pair(1,1);
            end
        end
        dual=0;contention=0;
        for(int n=0;n<4000;n++)begin
            cpu_addr=(random_value() & (WORDS-1))*4;
            gpu_addr=random_value() & (WORDS-16);
            cpu_write=random_value();gpu_write=random_value();gpu_mask=random_value();
            cpu_wdata=random_value();
            for(int i=0;i<16;i++)gpu_wdata[i]=random_value();
            pair(1,1);
        end
        gpu_write=0;gpu_mask='1;
        for(int row=0;row<WORDS/16;row++)begin gpu_addr=row*16;pair(0,1);end
        // Illegal writes cannot co-grant or alias row zero. Reset while the
        // second response is outstanding clears responses/fault and retains RAM.
        cpu_addr=WORDS*4;cpu_valid=1;cpu_write=1;
        gpu_addr=1;gpu_valid=1;gpu_write=1;gpu_mask='1;
        while(cpu_valid || gpu_valid)begin
            bit cf,gf;
            @(posedge clk);cf=cpu_valid && cpu_ready;gf=gpu_valid && gpu_ready;
            if(cf && gf)$fatal(1,"illegal double grant");
            @(negedge clk);
            if((cf || gf) && (!fault || cpu_rsp!==cf || gpu_rsp!==gf))$fatal(1,"invalid response");
            if(cf)cpu_valid=0;
            if(gf)gpu_valid=0;
        end
        reset=1;@(negedge clk);
        if(fault || cpu_rsp || gpu_rsp)$fatal(1,"reset outstanding response");
        reset=0;gpu_write=0;gpu_addr=0;pair(0,1);
        if(!dual || !contention)$fatal;
        $display("PASS mode=%0d words=%0d seed=%0d pairs=4000 dual=%0d conflict=%0d",MODE,WORDS,seed,dual,contention);
        $finish;
    end
    initial #500000 $fatal(1,"timeout");
endmodule
