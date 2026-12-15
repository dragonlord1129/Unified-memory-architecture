// Bounded properties of the actual 32-bit engine with arbitrary commands and
// port backpressure. Both memories return exactly one response next cycle.
module copy_dma_formal(input clk,reset,command,input [1:0] reg_index,
    input [31:0] wdata,read_data,input read_ready,write_ready);
    wire [31:0] status,read_addr,write_addr,write_data;
    wire busy,to_device,read_valid,write_valid;
    reg read_rsp,write_rsp,prev_busy,prev_dir,past_valid=0;
    reg held_read,held_write;
    reg [31:0] permit_read,permit_write,previous_data;
    reg [31:0] src,dst,len;
    wire legal=src[31:14]==0 && dst[31:14]==0 && src[13]!=dst[13] &&
               src[1:0]==0 && dst[1:0]==0 && len<=2048 &&
               ({1'b0,src[12:2]}+len[11:0])<=12'd2048 &&
               ({1'b0,dst[12:2]}+len[11:0])<=12'd2048;
    reg expect_error,expect_empty,was_reset;
    copy_dma dut(.*);
    always @(posedge clk) begin
        if(!past_valid) assume(reset);
        past_valid<=1;
        was_reset<=reset;
        read_rsp<=!reset && read_valid && read_ready;
        write_rsp<=!reset && write_valid && write_ready;
        held_read<=!reset && read_valid && !read_ready;
        held_write<=!reset && write_valid && !write_ready;
        permit_read<=read_addr;permit_write<=write_addr;previous_data<=write_data;
        prev_busy<=busy;prev_dir<=to_device;
        expect_error<=!reset && command && !busy && reg_index==3 && wdata==1 && !legal;
        expect_empty<=!reset && command && !busy && reg_index==3 && wdata==1 && legal && len==0;
        if(reset) begin src<=0;dst<=0;len<=0;end
        else if(command && !busy)case(reg_index)
            0:src<=wdata;1:dst<=wdata;2:len<=wdata;
        endcase
        if(past_valid)begin
            if(was_reset)assert(status==0 && !write_valid && !read_valid);
            if(expect_error)assert(status==4 && !write_valid && !read_valid);
            if(expect_empty)assert(status==2 && !write_valid && !read_valid);
            if(held_write)assert(write_valid && write_addr==permit_write && write_data==previous_data);
            if(held_read)assert(read_valid && read_addr==permit_read);
            if(prev_busy && busy && !was_reset)assert(to_device==prev_dir);
            if(write_valid)assert(busy && write_addr<8192 && write_addr[1:0]==0);
            if(read_valid)assert(busy && read_addr<8192 && read_addr[1:0]==0);
            assert(status==0 || status==1 || status==2 || status==4);
        end
    end
endmodule
