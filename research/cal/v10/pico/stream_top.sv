// Independent RTL fixture. The testbench supplies instruction ROM and preloads data.
// A common backing array represents either 512 shared or 256 + 256 private words.
// The debug port is read only by the testbench outside the counted interval.
`timescale 1ns/1ps
module stream_top(
    input logic clk,resetn,split,poll,
    input logic [6:0] n,
    input logic [1:0] spacing,
    input logic [31:0] insn,
    output logic [31:0] pc,
    input logic [8:0] index,
    input logic [31:0] preload,
    output logic [31:0] debug_word,
    output logic trap, begin_job, end_job, busy,
    output logic [31:0] check_sum, launches, copied, conflicts
);
    logic valid,fetch,ready;
    logic [31:0] addr,wd,rd;
    logic [3:0] we;
    picorv32 cpu(.clk(clk),.resetn(resetn),.trap(trap),
        .mem_valid(valid),.mem_instr(fetch),.mem_ready(ready),
        .mem_addr(addr),.mem_wdata(wd),.mem_wstrb(we),.mem_rdata(rd),
        .irq(0),.pcpi_wr(1'b0),.pcpi_rd(0),.pcpi_wait(1'b0),.pcpi_ready(1'b0));
    assign pc=addr;
    logic [31:0] mem [0:511];
    assign debug_word=mem[index];
    typedef enum logic [2:0] {IDLE,UPLOAD,READ_X,WRITE_Y,DRAIN} phase_t;
    phase_t phase;
    logic bank;
    logic [6:0] pos;
    logic [1:0] wait_left;
    logic [31:0] history1,history2,filtered;
    wire [8:0] src=split ? {1'b1,bank,pos} : {bank,1'b0,pos};
    wire [8:0] dst=split ? {1'b1,~bank,pos} : {~bank,1'b0,pos};
    wire [31:0] sample=mem[src];
    assign busy=phase!=IDLE;
    wire status_read=valid && !fetch && we==0 && addr==32'h10004;
    wire data_read=valid && !fetch && we==0 && addr>=32'h10200 && addr<32'h10400;
    assign ready=valid && !(status_read && !poll && busy);
    assign rd=fetch ? insn : (status_read ? {31'b0,busy} : mem[addr[10:2]]);
    wire store=valid && ready && !fetch && we==4'hf;
    assign begin_job=store && addr==32'h10010;
    assign end_job=store && addr==32'h10014;
    assign check_sum=wd;
    always_ff @(posedge clk) begin
        if(!resetn) begin
            mem[index]<=preload;
            phase<=IDLE; bank<=0; pos<=0; wait_left<=0;
            launches<=0; copied<=0; conflicts<=0;
            history1<=0; history2<=0; filtered<=0;
        end else begin
            if(valid && !fetch && !store && !status_read && !data_read)
                $fatal(1,"Unexpected data transaction");
            if(store && busy) $fatal(1,"Premature command");
            case (phase)
            IDLE: if(store) begin
                case(addr)
                32'h10000: phase<=UPLOAD;
                32'h10008: begin
                    phase<=READ_X;
                    history1<=0; history2<=0;
                    launches<=launches+1;
                end
                32'h1000c: phase<=DRAIN;
                32'h10010,32'h10014: ;
                default: $fatal(1,"Bad MMIO write");
                endcase
            end
            UPLOAD,DRAIN: begin
                if(!split || data_read) $fatal(1,"Invalid DMA ownership");
                if(wait_left!=0) wait_left<=wait_left-1;
                else begin
                    if(phase==UPLOAD) mem[{2'b10,pos}]<=mem[{2'b00,pos}];
                    else mem[{2'b00,pos}]<=sample;
                    copied<=copied+1;
                    if(pos==n-1) begin phase<=IDLE; pos<=0; end
                    else begin pos<=pos+1; wait_left<=spacing-1; end
                end
            end
            READ_X,WRITE_Y: begin
                // One data grant per cycle on the shared port. CPU always wins.
                if(!split && data_read) conflicts<=conflicts+1;
                else if(phase==READ_X) begin
                    filtered<=(sample+2*history1+history2+2)>>2;
                    history2<=history1; history1<=sample;
                    phase<=WRITE_Y;
                end else begin
                    mem[dst]<=filtered;
                    if(pos==n-1) begin phase<=IDLE; pos<=0; bank<=~bank; end
                    else begin pos<=pos+1; phase<=READ_X; end
                end
            end
            default: $fatal(1,"Invalid phase");
            endcase
        end
    end
endmodule
