`timescale 1ns/1ps
package system_tests;
    import uvm_pkg::*;
    `include "uvm_macros.svh"

    class bus_sample extends uvm_sequence_item;
        logic reset, busy, done, fault, cpu_fire, cpu_write, cpu_rsp;
        logic gpu_fire, gpu_write, gpu_rsp, contend;
        logic [31:0] cpu_addr, cpu_wdata, cpu_rdata;
        logic [15:0] gpu_addr, gpu_mask;
        logic [511:0] gpu_wdata, gpu_rdata;
        function new(); super.new("sample"); endfunction
    endclass

    class system_monitor extends uvm_monitor;
        `uvm_component_utils(system_monitor)
        virtual system_bus bus;
        uvm_analysis_port #(bus_sample) observed;
        function new(string name, uvm_component parent);
            super.new(name,parent);
            observed = new("observed",this);
        endfunction
        task run_phase(uvm_phase phase);
            bus_sample s;
            forever begin
                // Sample the values the synchronous DUT accepts before NBA updates.
                @(posedge bus.clk);
                s = new();
                {s.reset,s.busy,s.done,s.fault,s.cpu_fire,s.cpu_write,s.cpu_rsp,
                 s.gpu_fire,s.gpu_write,s.gpu_rsp,s.contend} =
                {bus.reset,bus.busy,bus.done,bus.fault,bus.cpu_fire,bus.cpu_write,bus.cpu_rsp,
                 bus.gpu_fire,bus.gpu_write,bus.gpu_rsp,bus.contend};
                {s.cpu_addr,s.cpu_wdata,s.cpu_rdata} = {bus.cpu_addr,bus.cpu_wdata,bus.cpu_rdata};
                {s.gpu_addr,s.gpu_mask,s.gpu_wdata,s.gpu_rdata} =
                    {bus.gpu_addr,bus.gpu_mask,bus.gpu_wdata,bus.gpu_rdata};
                observed.write(s);
            end
        endtask
    endclass

    class system_scoreboard extends uvm_scoreboard;
        `uvm_component_utils(system_scoreboard)
        uvm_analysis_imp #(bus_sample,system_scoreboard) sink;
        string kernel;
        // Inputs, output sentinel, and reference SRAM come only from observed writes.
        logic [31:0] mirror[48], golden[16], expected_cpu;
        logic [511:0] expected_line;
        bit [47:0] initialized;
        bit [15:0] produced, consumed;
        bit pending_cpu, pending_gpu, check_cpu, check_gpu, signature;
        bit running, completed, passed;
        int launches, completions, reads, contention, busy_polls;
        function new(string name, uvm_component parent);
            super.new(name,parent);
            sink = new("sink",this);
        endfunction

        function void launch();
            int unsigned total;
            if (initialized != '1 || (launches && consumed != '1) || running)
                `uvm_fatal("LAUNCH","Incomplete buffers, readback, or overlapping launch")
            for (int i=0;i<16;i++) begin
                case (kernel)
                    "add": total = mirror[i] + mirror[16+i];
                    "dot": total = mirror[i] * mirror[16+i];
                    "mul": begin
                        total = 0;
                        for (int k=0;k<4;k++)
                            total += mirror[(i/4)*4+k] * mirror[16+4*k+i%4];
                    end
                    default: `uvm_fatal("CONFIG","Unknown kernel")
                endcase
                golden[i] = total & 'hffff;
            end
            launches++; running = 1; completed = 0;
            produced = 0; consumed = 0; initialized = 0;
        endfunction

        function void cpu_request(bus_sample s);
            int word_index;
            if ($isunknown({s.cpu_addr,s.cpu_write}) || s.cpu_addr[1:0] != 0)
                `uvm_fatal("CPU","Invalid CPU address or control")
            check_cpu = !s.cpu_write;
            case (s.cpu_addr)
                'h4000: begin
                    if (!s.cpu_write || s.cpu_wdata !== 1) `uvm_fatal("MMIO","Unexpected start access")
                    launch();
                end
                'h4004: begin
                    if (s.cpu_write) `uvm_fatal("MMIO","Unexpected status write")
                    expected_cpu = {30'b0,s.done,s.busy};
                    if (s.busy) busy_polls++;
                end
                'h100: begin
                    if (!s.cpu_write || s.cpu_wdata !== 1 || launches != 2 ||
                        completions != 2 || consumed != '1 || reads != 32)
                        `uvm_fatal("SIGNATURE","Firmware or independent readback failed")
                    signature = 1;
                end
                default: begin
                    if (s.cpu_addr >= 192) `uvm_fatal("CPU","Unexpected buffer address")
                    word_index = s.cpu_addr >> 2;
                    if (s.cpu_write) begin
                        if (running || initialized[word_index] || $isunknown(s.cpu_wdata))
                            `uvm_fatal("INIT","Unexpected or unknown CPU initialization store")
                        mirror[word_index] = s.cpu_wdata;
                        initialized[word_index] = 1;
                    end else begin
                        expected_cpu = mirror[word_index];
                        if (word_index >= 32) begin
                            if (!completed || !s.done || consumed[word_index-32])
                                `uvm_fatal("READBACK","Early or duplicate output read")
                            expected_cpu = golden[word_index-32];
                            consumed[word_index-32] = 1;
                            reads++;
                        end
                    end
                end
            endcase
        endfunction

        function void gpu_request(bus_sample s);
            int w;
            if (!running || $isunknown({s.gpu_addr,s.gpu_write}) ||
                s.gpu_addr[3:0] != 0 || s.gpu_addr > 32)
                `uvm_fatal("GPU","Unexpected line request")
            check_gpu = !s.gpu_write;
            if (s.gpu_write && (s.gpu_addr != 32 || $isunknown(s.gpu_mask) || s.gpu_mask == 0))
                `uvm_fatal("GPU","Invalid output store")
            for (int i=0;i<16;i++) begin
                w = s.gpu_addr+i;
                if (!s.gpu_write) expected_line[32*i+:32] = mirror[w];
                else if (s.gpu_mask[i]) begin
                    if (s.gpu_wdata[32*i+:32] !== golden[i])
                        `uvm_fatal("RESULT",$sformatf("Kernel %s word %0d expected %h got %h",
                                    kernel,i,golden[i],s.gpu_wdata[32*i+:32]))
                    produced[i] = 1;
                    mirror[w] = s.gpu_wdata[32*i+:32];
                end
            end
        endfunction

        function void write(bus_sample s);
            if (s.reset) begin
                pending_cpu=0; pending_gpu=0; signature=0; passed=0;
                running=0; completed=0; initialized=0; produced=0; consumed=0;
                launches=0; completions=0; reads=0; contention=0; busy_polls=0;
                return;
            end
            if ($isunknown({s.busy,s.done,s.fault,s.cpu_fire,s.gpu_fire}) ||
                s.fault || (s.busy && s.done)) `uvm_fatal("STATE","Invalid SoC state")
            if (s.cpu_rsp !== pending_cpu || s.gpu_rsp !== pending_gpu)
                `uvm_fatal("RESPONSE","Missing, extra, or misrouted response")
            if (pending_cpu && check_cpu && s.cpu_rdata !== expected_cpu)
                `uvm_fatal("CPU_DATA",$sformatf("Expected %h got %h",expected_cpu,s.cpu_rdata))
            if (pending_gpu && check_gpu && s.gpu_rdata !== expected_line)
                `uvm_fatal("GPU_DATA","Returned GPU line differs from reference SRAM")
            if (signature && pending_cpu) passed=1;
            pending_cpu=s.cpu_fire; pending_gpu=s.gpu_fire;
            if (s.contend) contention++;
            if (running && !s.busy) begin
                if (!s.done || produced != '1 || s.gpu_rsp || s.gpu_fire)
                    `uvm_fatal("DONE","Premature completion")
                running=0; completed=1; completions++;
            end else if (!running && (s.busy || s.done !== completed))
                `uvm_fatal("STATE","Unexpected busy or sticky done transition")
            if (s.cpu_fire && s.gpu_fire && s.cpu_addr < 'h4000)
                `uvm_fatal("ARBITER","Simultaneous SRAM grants")
            if (s.cpu_fire) cpu_request(s);
            if (s.gpu_fire) gpu_request(s);
        endfunction
    endclass

    class system_test extends uvm_test;
        `uvm_component_utils(system_test)
        system_monitor monitor;
        system_scoreboard sb;
        virtual system_bus bus;
        function new(string name,uvm_component parent); super.new(name,parent); endfunction
        function void build_phase(uvm_phase phase);
            super.build_phase(phase);
            monitor=system_monitor::type_id::create("monitor",this);
            sb=system_scoreboard::type_id::create("scoreboard",this);
            if (!uvm_config_db#(virtual system_bus)::get(this,"","bus",bus))
                `uvm_fatal("CONFIG","Missing interface")
            monitor.bus=bus;
            if (!$value$plusargs("KERNEL=%s",sb.kernel)) `uvm_fatal("CONFIG","Missing kernel")
        endfunction
        function void connect_phase(uvm_phase phase);
            monitor.observed.connect(sb.sink);
        endfunction
        task run_phase(uvm_phase phase);
            bit interrupted;
            phase.raise_objection(this);
            repeat (4) @(negedge bus.clk);
            bus.reset=0;
            for (int cycle=0;cycle<30000;cycle++) begin
                @(negedge bus.clk);
                // Restart after an accepted GPU read, while the kernel is in flight.
                if (!interrupted && bus.busy && bus.gpu_rsp) begin
                    interrupted=1; bus.reset=1;
                    repeat (3) @(negedge bus.clk);
                    bus.reset=0;
                end
                if (sb.passed) begin
                    if (!interrupted || !sb.busy_polls || (sb.kernel == "mul" && !sb.contention)) `uvm_fatal("COVERAGE","Missing reset, busy poll, or matrix-multiply contention")
                    `uvm_info("SYSTEM_PASS",$sformatf("%s: restarted during GPU traffic, %0d completions, %0d readbacks, %0d contention cycles",
                              sb.kernel,sb.completions,sb.reads,sb.contention),UVM_LOW)
                    phase.drop_objection(this);
                    return;
                end
            end
            `uvm_fatal("WATCHDOG","System did not finish")
        endtask
    endclass
endpackage
