RTL := $(sort $(wildcard rtl/cpu/*.v rtl/gpu/*.v rtl/gpu/*.sv rtl/*.sv))
KERNELS := add dot mul
.PHONY: test firmware $(KERNELS)
test: $(KERNELS)
firmware:
	python3 programs/build_demo.py
$(KERNELS):
	@mkdir -p build
	iverilog -g2012 -s soc_tb -Psoc_tb.CPU_IMAGE='"programs/cpu_$@.hex"' -Psoc_tb.GPU_IMAGE='"programs/gpu_$@.hex"' -o build/$@ $(RTL) tests/soc_tb.sv
	vvp build/$@

.PHONY: shared_sram coalescer cpu_stall
test: shared_sram coalescer cpu_stall
shared_sram coalescer cpu_stall:
	@mkdir -p build
	iverilog -g2012 -s $@_tb -o build/$@ $(RTL) tests/$@_tb.sv
	vvp build/$@

.PHONY: lint
lint:
	verilator --lint-only --top-module uma_soc $(RTL)

VIVADO ?= vivado
PART ?= xc7z020clg400-1
CLOCK_MHZ ?= 50
.PHONY: fpga
fpga:
	@mkdir -p build/fpga
	cd build/fpga && "$(VIVADO)" -mode batch -nojournal -log vivado.log -source ../../fpga/implement.tcl -tclargs "$(PART)" "$(CLOCK_MHZ)"

UVM_SEED ?= 1729
XSIM_BIN ?= $(dir $(VIVADO))
.PHONY: uvm
uvm:
	python3 tests/uvm/run.py --seed "$(UVM_SEED)" --bin "$(if $(filter ./,$(XSIM_BIN)),,$(XSIM_BIN))"

.PHONY: verify
verify: lint test uvm
