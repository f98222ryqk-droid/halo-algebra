# WORST_CASE.md

Static worst-case cycle bound for the packed 16-byte default path.

## Theorem-shaped statement

**Assumptions.** (A1) No cache misses: all code and constants are in cache and each load/store costs the fixed allowances in the latency table. (A2) No interrupts, page faults, context switches or preemption. (A3) Constant clock: one cycle is one core clock; TSC and core clock scale together and the frequency does not change. (A4) In-order serial dependency schedule: one lane executes the assembly instructions in program order, and each instruction waits for the worst-case latency of the previous instruction. (A5) Every instruction has the worst-case latency in the table below; an instruction with any memory operand is charged at least 5 cycles. (A6) Call sites are expanded by their static multiplicity; the probes are straight-line with 0 branch instructions, so no path speculation is needed. (A7) `divsd`/`vdivsd` and `sqrtsd`/`vsqrtsd` are assumed to complete within 25 cycles. `divsd` latency can depend on operand bits and on the microarchitecture; 25 cycles is a conservative cap for the measured Zen-2 class CPU. (A8) No external libm call or unbounded-latency instruction occurs in the path; the probes call only code present in the compiled object.

**Theorem.** Under A1-A8, one lane evaluation of probe P costs at most B(P) cycles, where B(P) is the sum over every executed static instruction of its table latency, with callee bodies counted once per static call site. This is a worst-case upper bound for the listed CPU class, not a hardware-independent guarantee for all x86 cores.

## Latency table (cycles, worst case, serial schedule)

| Instruction class | Latency |
|---|---:|
| integer move/ALU/bit/shift/compare/set/cmov/lea | 1 |
| any instruction with a memory operand (charged at least) | 5 |
| integer multiply (`imul`/`mul`) | 4 |
| int/double convert | 4 |
| `mulsd`/`addsd`/`subsd` and `vmulsd`/`vaddsd`/`vsubsd` | 4 |
| `vfmadd`/`vfmsub`/`vfnmadd` family | 4 |
| `divsd`/`vdivsd` | 25 (microarchitecture-dependent; assumed cap) |
| `sqrtsd`/`vsqrtsd` | 25 |
| call/ret/other | 1 |

## Bound per probe

O2 and O3 instruction counts are executed instructions (callee bodies expanded by static call multiplicity) and the serial worst-case bounds are cycles per lane. Measured median is from the 64-lane TSC harness at -O3 (median of timed trials; primitives use the w64 median, composites use the composite harness median). The ratio is O3 bound / measured median; it is about 2.5x-4.7x because the bound serializes every independent instruction and compares single-lane latency with 64-lane throughput.

| Probe | O2 instr | O2 bound | O3 instr | O3 bound | Measured median | O3 bound/median |
|---|---:|---:|---:|---:|---:|---:|
| `i_add` | 233 | 249 | 233 | 249 | 58.64 | 4.25 |
| `i_sub` | 242 | 270 | 244 | 280 | 59.90 | 4.67 |
| `i_mul` | 96 | 102 | 96 | 102 | 33.65 | 3.03 |
| `i_div` | 212 | 308 | 212 | 308 | 103.46 | 2.98 |
| `i_abs` | 5 | 5 | 5 | 5 | - | - |
| `i_sel` | 4 | 4 | 4 | 4 | - | - |
| `i_cmp` | 29 | 29 | 29 | 29 | - | - |
| `i_recip` | 215 | 310 | 215 | 310 | - | - |
| `i_fma` | 293 | 437 | 293 | 437 | - | - |
| `h_exp` | 670 | 1962 | 670 | 1962 | 750.35 | 2.61 |
| `h_log` | 860 | 3033 | 860 | 3033 | 713.54 | 4.25 |
| `h_sin` | 815 | 2327 | 815 | 2327 | 802.87 | 2.90 |
| `h_cos` | 825 | 2333 | 825 | 2333 | 787.99 | 2.96 |
| `h_sqrt` | 6059 | 8168 | 6059 | 8168 | 3376.31 | 2.42 |
| `h_root5` | 10350 | 13736 | 9630 | 12728 | 3586.44 | 3.55 |
| `h_falloff` | 1622 | 4521 | 1622 | 4525 | 1622.63 | 2.79 |

## Notes and limits

- The bound is deliberately loose. It sums every instruction as if each waits for the full latency of the previous one. Real out-of-order CPUs overlap independent instructions and issue several per cycle. The measured ratio is about 2.5x-4.7x above the median, not a prediction of normal speed.
- `no cache misses`, `no interrupts`, `constant frequency`, and `worst-case latency per instruction` are assumptions, not measurements. A cache miss, interrupt, frequency drop, or a divider slower than 25 cycles breaks the numeric bound.
- The only instruction with a microarchitecture-dependent latency in the path is `divsd`/`vdivsd`. It appears in `i_div`, `i_recip`, the div probe, log/root probes, and composites that use division. If a different CPU has a slower divider, or if operand-dependent latency exceeds 25 cycles, the bound increases by 25 cycles per division call; the claim is still bounded because the instruction count is fixed, but this table would need a new latency entry.
- No unbounded or data-dependent instruction other than the divider exists in the compiled path: there are no libm calls, no branches, and no loops.
- This file records the bound and assumptions; S01 moves to met only because the bound covers every packed primitive in the default path. S13 stays partial because its GPU evidence is still software Vulkan (llvmpipe/lavapipe), not hardware.
