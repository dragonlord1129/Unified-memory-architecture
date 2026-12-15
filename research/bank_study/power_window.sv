// Wrap the same oracle-checked benchmark used for the cycle study. Stop at
// the falling edges after marker acceptance, away from the NBA update region.
`ifndef STUDY_MODE
`define STUDY_MODE 0
`endif
module power_window;
    benchmark_tb #(.MODE(`STUDY_MODE)) run_case();
    reg [1:0] marker=0;
    always @(posedge run_case.clk) begin
        marker<=0;
        if(!run_case.reset && run_case.scalar_fire && run_case.dut.cpu_write &&
            run_case.dut.cpu_addr=='h1ff0) marker<=run_case.dut.cpu_wdata[1:0];
    end
    always @(negedge run_case.clk) if(marker==1 || marker==2) begin
        $display("POWER_MARK %0d %0t",marker,$time);
        $stop;
    end
endmodule
