# Project-level Makefile
# Usage: make lint | make sim | make clean

# -Wno-DECLFILENAME: kebab-case filenames (Decision 13) can't match SV
# identifiers exactly since SV disallows hyphens

.PHONY: lint sim clean

RTL_SOURCES = $(shell find rtl -name '*.sv')

lint:
	verilator --lint-only -Wall -Wno-DECLFILENAME $(RTL_SOURCES)

TB_DIRS = $(dir $(shell find tb -name Makefile))

sim:
	@for d in $(TB_DIRS); do $(MAKE) -C $$d || exit 1; done

clean:
	@for d in $(TB_DIRS); do $(MAKE) -C $$d clean || exit 1; done
	rm -rf $(addsuffix sim_build,$(TB_DIRS))
	rm -f $(addsuffix results.xml,$(TB_DIRS))