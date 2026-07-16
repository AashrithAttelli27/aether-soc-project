# Project-level Makefile
# Usage: make lint | make sim | make clean

# -Wno-DECLFILENAME: kebab-case filenames (Decision 13) can't match SV
# identifiers exactly since SV disallows hyphens
lint:
	verilator --lint-only -Wall -Wno-DECLFILENAME rtl/cpu/fetch/counter.sv rtl/interconnect/axi4/axi4-interface.sv

sim:
	$(MAKE) -C tb/cpu/fetch

clean:
	$(MAKE) -C tb/cpu/fetch clean
	rm -rf tb/cpu/fetch/sim_build
	rm -f tb/cpu/fetch/results.xml