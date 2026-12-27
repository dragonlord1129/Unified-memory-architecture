// Word stream between two physically independent memories. One buffered word;
// the next read may be accepted on the edge that consumes the buffered write.
module copy_dma #(parameter DMA_GAP=0) (
    input clk, reset, command, input [1:0] reg_index, input [31:0] wdata,
    output reg [31:0] status,
    output busy, output reg to_device,
    output read_valid, input read_ready, read_rsp, input [31:0] read_data,
    output write_valid, input write_ready, write_rsp,
    output reg [31:0] read_addr, write_addr, write_data
);
    reg [31:0] src, dst, length, unread, unwritten;
    reg reading, buffered, writing, completed, error, running;
    assign busy = running;
    always @* status = {29'd0,error,completed,running};
    assign write_valid = running && buffered && !writing;
    wire pop = write_valid && write_ready;
    // Throttle read issue only. Never withdraw a pending handshake.
    localparam DW = $clog2(DMA_GAP+2);
    reg [DW-1:0] delay_count;
    always @(posedge clk) begin
        if (reset || !running) delay_count <= 0;
        else if (read_valid && read_ready) delay_count <= DW'(DMA_GAP+1);
        else if (delay_count!=0) delay_count <= delay_count-1'b1;
    end
    assign read_valid = (DMA_GAP==0 || delay_count==0) && running && unread != 0 && !reading && (!buffered || pop);
    wire valid_range = src < 'h4000 && dst < 'h4000 && src[13]!=dst[13] &&
        src[1:0]==0 && dst[1:0]==0 && length <= 2048 &&
        length <= (32'h2000-{19'd0,src[12:0]})/4 &&
        length <= (32'h2000-{19'd0,dst[12:0]})/4;
    always @(posedge clk) begin
        if(reset) begin
            running<=0; completed<=0; error<=0; reading<=0; writing<=0;
            buffered<=0; src<=0; dst<=0; length<=0; to_device<=0;
            unread<=0; unwritten<=0; read_addr<=0; write_addr<=0; write_data<=0;
        end else if(!running && command) begin
            case(reg_index)
            0: src<=wdata;
            1: dst<=wdata;
            2: length<=wdata;
            3: if(wdata==1) begin
                error<=!valid_range; completed<=valid_range && length==0;
                running<=valid_range && length!=0; to_device<=dst[13];
                read_addr<={19'd0,src[12:0]}; write_addr<={19'd0,dst[12:0]};
                unread<=length; unwritten<=length;
            end
            endcase
        end else if(running) begin
            if(read_valid && read_ready) begin reading<=1; unread<=unread-1; read_addr<=read_addr+4; end
            if(read_rsp && reading) begin reading<=0; buffered<=1; write_data<=read_data; end
            if(pop) begin buffered<=0; writing<=1; write_addr<=write_addr+4; end
            if(write_rsp && writing) begin
                writing<=0; unwritten<=unwritten-1;
                if(unwritten==1) begin running<=0; completed<=1; end
            end
        end
    end
endmodule
