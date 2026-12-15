// Independent source and destination models with different ready patterns.
module copy_dma_tb;
    bit clk=0,reset=1,command=0;always #5 clk=!clk;
    reg [1:0] reg_index;reg [31:0] wdata,read_data;
    wire [31:0] status,read_addr,write_addr,write_data;
    wire busy,to_device,read_valid,write_valid;
    bit read_rsp=0,write_rsp=0;
    integer tick=0,reads=0,writes=0,base_r,base_w;
    wire read_ready=tick%3!=0 && !read_rsp,write_ready=tick%5<3 && !write_rsp;
    copy_dma dut(.*);
    always @(posedge clk)begin
        tick<=tick+1;
        read_rsp<=!reset && read_valid && read_ready;
        write_rsp<=!reset && write_valid && write_ready;
        if(!reset && read_valid && read_ready)begin
            if(read_addr!==base_r+reads*4)$fatal(1,"read order");
            read_data<=read_addr ^ 'hdeed;reads++;
        end
        if(!reset && write_valid && write_ready)begin
            if(write_addr!==base_w+writes*4 || write_data!==((base_r+writes*4)^'hdeed))$fatal(1,"write order");
            writes++;
        end
    end
    task automatic wr(input int idx,val);
        reg_index=idx;wdata=val;command=1;@(negedge clk);command=0;
    endtask
    task automatic transfer(input int src,dst,n,input bit legal);
        base_r=src&8191;base_w=dst&8191;reads=0;writes=0;
        wr(0,src);wr(1,dst);wr(2,n);wr(3,1);
        if(busy && to_device!==dst[13])$fatal(1,"direction");
        if(busy)wr(3,1);
        while(busy)@(negedge clk);
        if(status!==(legal?2:4) || writes!=(legal?n:0) || reads!=writes)$fatal(1,"completion");
    endtask
    initial begin
        repeat(2)@(negedge clk);reset=0;
        transfer(0,8192,0,1);transfer(0,8192,2048,1);transfer(16380,8188,1,1);
        transfer(8188,8192,2,0);transfer(1,8192,1,0);transfer(0,4,1,0);
        transfer(-4,8192,1,0);transfer(0,8192,-1,0);transfer(0,8192,2049,0);
        base_r=0;base_w=0;reads=0;writes=0;
        wr(2,32);wr(3,1);repeat(6)@(negedge clk);reset=1;@(negedge clk);
        if(busy || status!=0 || read_valid || write_valid)$fatal(1,"reset");
        reset=0;transfer(8192,0,32,1);
        $display("PASS DMA legal, invalid, busy start, backpressure, reset and directions");$finish;
    end
    initial #500000 $fatal(1,"timeout");
endmodule
