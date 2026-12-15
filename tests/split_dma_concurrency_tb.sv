module split_dma_concurrency_tb;
    bit clk=0,reset=1,command=0,cpu_valid=0,cpu_write=0,gpu_valid=0,gpu_write=0;
    reg [1:0] reg_index;
    reg [31:0] cpu_addr,cpu_wdata,gpu_wdata[0:15];
    reg [15:0] gpu_addr=0,gpu_mask='1;
    wire [31:0] dma_status,cpu_rdata,gpu_rdata[0:15];
    wire cpu_ready,cpu_rsp,gpu_ready,gpu_rsp,fault;
    always #5 clk=!clk;
    split_sram #(.DMA(1)) dut(.*);
    task automatic scalar(input bit write_word,input int addr,value);
        cpu_valid=1;cpu_write=write_word;cpu_addr=addr;cpu_wdata=value;
        do @(posedge clk);while(!cpu_ready);
        @(negedge clk);cpu_valid=0;
        if(!cpu_rsp || (!write_word && cpu_rdata!==value))$fatal(1,"CPU word at %h",addr);
        @(negedge clk);
    endtask
    task automatic reg_write(input int idx,value);
        reg_index=idx;cpu_wdata=value;command=1;@(negedge clk);command=0;
    endtask
    initial begin
        repeat(2)@(negedge clk);reset=0;
        for(int i=0;i<16;i++)scalar(1,4*i,100+i);
        reg_write(0,0);reg_write(1,'h2000);reg_write(2,16);reg_write(3,1);
        // A CPU load is held until DMA relinquishes the scalar ports.
        cpu_valid=1;cpu_write=0;cpu_addr=12;
        while(dma_status[0])begin
            @(posedge clk);
            if(cpu_ready || cpu_rsp)$fatal(1,"CPU accepted or spurious response during DMA");
            @(negedge clk);
        end
        if(dma_status!==2)$fatal(1,"DMA completion");
        do @(posedge clk);while(!cpu_ready);
        @(negedge clk);cpu_valid=0;
        if(!cpu_rsp || cpu_rdata!==103)$fatal(1,"held host load");
        @(negedge clk);gpu_valid=1;
        do @(posedge clk);while(!gpu_ready);
        @(negedge clk);gpu_valid=0;
        if(!gpu_rsp)$fatal(1,"missing GPU response");
        for(int i=0;i<16;i++)if(gpu_rdata[i]!==100+i)$fatal(1,"device copy");
        // Reject a descriptor that would wrap into the next aperture.
        reg_write(0,0);reg_write(1,'h3ffc);reg_write(2,2);reg_write(3,1);
        if(dma_status!==4 || fault)$fatal(1,"bad descriptor");
        for(int i=0;i<16;i++)scalar(0,'h2000+4*i,100+i);
        $display("PASS DMA held CPU load, independent GPU result check and invalid descriptor");$finish;
    end
    initial #10000 $fatal(1,"timeout");
endmodule
