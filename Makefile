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

STUDY := research/bank_study
.PHONY: research-memory-test research-baseline research-polling research-smoke research-dma research-ablation research-contention research-reuse research-alignment research-full research-plots
research-memory-test:
	@mkdir -p build/bank_study
	iverilog -g2012 -s copy_dma_tb -o build/bank_study/dma_test rtl/copy_dma.sv tests/copy_dma_tb.sv
	vvp build/bank_study/dma_test
	iverilog -g2012 -s split_dma_concurrency_tb -o build/bank_study/split_dma_test rtl/copy_dma.sv rtl/split_sram.sv rtl/scalar_sram.sv rtl/shared_sram.sv tests/split_dma_concurrency_tb.sv
	vvp build/bank_study/split_dma_test
	@set -e; for mode in 1 2; do for words in 1024 2048 4096 8192 16384; do \
	  iverilog -g2012 -s bank_concurrency_tb -Pbank_concurrency_tb.MODE=$$mode -Pbank_concurrency_tb.WORDS=$$words -o build/bank_study/bank_test rtl/shared_sram.sv tests/bank_concurrency_tb.sv; \
	  for seed in 17 1729 8041; do vvp build/bank_study/bank_test +SEED=$$seed; done; done; done
research-baseline research-polling research-smoke research-dma research-ablation research-contention research-reuse research-alignment research-full:
	python3 $(STUDY)/run.py $(@:research-%=%)
research-plots:
	python3 $(STUDY)/analysis.py
.PHONY: research-residency research-arbitration research-scalability
research-residency:
	python3 $(STUDY)/residency.py
research-arbitration research-scalability: research-memory-test
.PHONY: research-controller-traffic
research-controller-traffic:
	python3 $(STUDY)/traffic.py
.PHONY: research-arithmetic research-dma-formal research-check
research-arithmetic:
	python3 $(STUDY)/arithmetic.py
research-dma-formal:
	yosys -s $(STUDY)/dma_formal.ys
research-check:
	python3 $(STUDY)/check_results.py
