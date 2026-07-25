# ================================================================
# Testbench : test-fetch          Project : custom-soc-project
# Description : cocotb testbench for the fetch stage. Verifies the
#               PC update priority chain:
#               reset > flush > branch redirect > stall > PC+4
# DUT         : rtl/cpu/fetch/fetch.sv
# ================================================================

import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

# RESET_VECTOR is defined once in tb/cpu/fetch/Makefile, passed to
# Verilator via -G and exported to the environment so both the RTL
# and this testbench read the same value (no drift).
RESET_VECTOR = int(os.environ["RESET_VECTOR"], 0)

# Arbitrary but full-width, instruction-aligned targets in the DRAM
# region (Decision 12a). Full width so a bug mangling the upper bits
# can't pass silently.
FLUSH_TARGET = 0x80000100
BRANCH_TARGET = 0x80000200

CLK_PERIOD_NS = 10
SETTLE_NS = 1  # nudge past the NBA region so reads see post-edge values


async def step(dut):
    """Advance one clock edge, then settle so reads are stable."""
    await RisingEdge(dut.clk)
    await Timer(SETTLE_NS, units="ns")


def idle(dut):
    """Deassert all control inputs (targets stay driven)."""
    dut.rst.value = 0
    dut.flush_valid.value = 0
    dut.branch_redirect_valid.value = 0
    dut.stall.value = 0


@cocotb.test()
async def test_fetch(dut):
    clock = Clock(dut.clk, CLK_PERIOD_NS, units="ns")
    cocotb.start_soon(clock.start())

    # Initialize all inputs to known values before the first edge 
    idle(dut)
    dut.flush_target.value = FLUSH_TARGET
    dut.branch_redirect_target.value = BRANCH_TARGET

    # Test 1: reset -> PC = RESET_VECTOR 
    dut.rst.value = 1
    await step(dut)
    assert dut.pc.value == RESET_VECTOR, f"reset: expected {RESET_VECTOR:#x}, got {int(dut.pc.value):#x}"

    # Test 2: flush alone -> PC = flush_target
    dut.rst.value = 0
    dut.flush_valid.value = 1
    await step(dut)
    assert dut.pc.value == FLUSH_TARGET, f"flush: expected {FLUSH_TARGET:#x}, got {int(dut.pc.value):#x}"

    # Test 3: branch redirect alone -> PC = branch_redirect_target 
    dut.flush_valid.value = 0
    dut.branch_redirect_valid.value = 1
    await step(dut)
    assert dut.pc.value == BRANCH_TARGET, f"branch redirect: expected {BRANCH_TARGET:#x}, got {int(dut.pc.value):#x}"

    #  Test 4: stall alone -> PC holds 
    dut.branch_redirect_valid.value = 0
    dut.stall.value = 1
    prev_pc = int(dut.pc.value)
    await step(dut)
    assert dut.pc.value == prev_pc, f"stall: expected hold at {prev_pc:#x}, got {int(dut.pc.value):#x}"

    # Test 5: nothing asserted -> PC advances by 4 
    dut.stall.value = 0
    prev_pc = int(dut.pc.value)
    await step(dut)
    assert dut.pc.value == prev_pc + 4, f"default: expected {prev_pc + 4:#x}, got {int(dut.pc.value):#x}"

    # Test 6: flush + branch redirect -> flush wins 
    dut.flush_valid.value = 1
    dut.branch_redirect_valid.value = 1
    await step(dut)
    assert dut.pc.value == FLUSH_TARGET, f"flush vs branch: expected {FLUSH_TARGET:#x}, got {int(dut.pc.value):#x}"

    # Settle: move PC off FLUSH_TARGET so the next test can distinguish
    idle(dut)
    await step(dut)  # PC = FLUSH_TARGET + 4

    # Test 7: flush + stall -> flush wins (stall can't block a redirect)
    dut.flush_valid.value = 1
    dut.stall.value = 1
    await step(dut)
    assert dut.pc.value == FLUSH_TARGET, f"flush vs stall: expected {FLUSH_TARGET:#x}, got {int(dut.pc.value):#x}"

    # Settle again for the same reason.
    idle(dut)
    await step(dut)  # PC = FLUSH_TARGET + 4

    # Test 8: branch redirect + stall -> branch redirect wins 
    dut.branch_redirect_valid.value = 1
    dut.stall.value = 1
    await step(dut)
    assert dut.pc.value == BRANCH_TARGET, \
        f"branch vs stall: expected {BRANCH_TARGET:#x}, got {int(dut.pc.value):#x}"

    # Leave the DUT in a clean state.
    idle(dut)