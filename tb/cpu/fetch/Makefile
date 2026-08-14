SIM = verilator
TOPLEVEL_LANG = verilog
VERILOG_SOURCES = $(CURDIR)/../../../rtl/cpu/fetch/fetch.sv
TOPLEVEL = fetch
MODULE = test-fetch
RESET_VECTOR ?= 0x80000000
COMPILE_ARGS += -GRESET_VECTOR=$(RESET_VECTOR)
export RESET_VECTOR


include $(shell cocotb-config --makefiles)/Makefile.sim