# CYCLE_TIMING.md

## Scope

CPU: AMD Ryzen 7 3800X 8-Core Processor.
Timer: `rdtsc` (TSC ticks on x86; 1 tick is one nominal CPU cycle on this machine).
These are **CPU cycles on this machine**. **GPU timing was not measured.**
Each binary runs 3 passes; each pass has 5 timed trials. Each trial calls one helper on a fixed 64-lane vector 300 times. The reported number is the median of all 15 trial values, with the FMA and no-FMA binaries alternating between passes.
The source is compiled once with `-mfma` and once with `-mno-fma`; both use `-O2 -ffp-contract=off -frandom-seed=halo`.
Without `-mfma`, the portable `fma()` call in TwoProd goes through libm, so the no-FMA column measures that slower path.
The loop accumulates output into a volatile sink to stop dead-code removal; a small loop/accumulator overhead is included in every call.

Reproduce: `python3 tools/cycle_bench.py`

## Per-helper cycles per call

| Helper | FMA enabled (cycles/call) | FMA disabled (cycles/call) | No-FMA / FMA |
|---|---:|---:|---:|
| `h_add` | 63.99 | 63.94 | 1.00x |
| `h_add_bl` | 217.60 | 238.89 | 1.10x |
| `h_norm` | 32.27 | 33.61 | 1.04x |
| `h_norm_bl` | 107.50 | 109.23 | 1.02x |
| `h_sub_bl` | 217.25 | 311.99 | 1.44x |
| `h_mul` | 41.34 | 51.72 | 1.25x |
| `h_fma` | 86.62 | 182.64 | 2.11x |
| `h_div` | 787.72 | 517.32 | 0.66x |
| `h_exp` | 2952.57 | 2966.71 | 1.00x |
| `h_log` | 4095.09 | 5661.88 | 1.38x |
| `h_sin` | 2640.19 | 3576.10 | 1.35x |
| `h_cos` | 3290.98 | 3042.39 | 0.92x |
| `h_root2` | 15279.38 | 13366.65 | 0.87x |
| `h_root5` | 18079.91 | 17126.75 | 0.95x |

## Branchy add vs branchless add on uniform and mixed lanes

Uniform lanes: every lane uses `(0.75, 1e-18, 1)` and `(0.5, 0, 1)`, so all lanes take the same branch path.
Mixed lanes: 8 repeating lane cases with zero operands, exponent swaps, exponent gaps > 1022, and cancellation.

| Case | FMA enabled (cycles/call) | FMA disabled (cycles/call) |
|---|---:|---:|
| `h_add_uniform` | 63.99 | 66.45 |
| `h_add_bl_uniform` | 218.86 | 273.29 |
| `h_add_mixed` | 36.52 | 37.67 |
| `h_add_bl_mixed` | 219.26 | 257.88 |

Uniform FMA: branchy 63.99 vs branchless 218.86 cycles/call.
Uniform no-FMA: branchy 66.45 vs branchless 273.29 cycles/call.

Mixed FMA: branchy 36.52 vs branchless 219.26 cycles/call.
Mixed no-FMA: branchy 37.67 vs branchless 257.88 cycles/call.

## Branchless instruction trade-off (guardrail 3)

| Helper | Instructions | Branches | Warp view |
|---|---:|---:|---|
| `h_norm` (default) | 112 | 18 | lanes can take different branch paths; mixed lanes serialize on a GPU |
| `h_norm_bl` | 266 | 0 | all lanes execute the same mask/select instruction stream |
| `h_add` (default) | 184 | 25 | lanes can take different zero/swap/far paths; mixed lanes serialize |
| `h_add_bl` | 416 | 0 | all lanes execute the same mask/select instruction stream |
| `h_sub_bl` | 434 | 0 | all lanes execute the same mask/select instruction stream |
| `h_pow2i_bl` | 37 | 0 | uniform mask/select stream |
| `h_sc_bl` | 46 | 0 | uniform mask/select stream |
| `h_frexp_bl` | 52 | 0 | uniform bit-extraction stream |

The branchless path has **more instructions** than the branchy path, so guardrail 3 keeps the branchy helpers as the default.
`h_add_bl` and `h_norm_bl` are shipped as opt-in variants; no instruction decrease is claimed.
The remaining default-helper branches that cannot be removed with a strict instruction decrease: `h_pow2i` keeps one exponent-clamp branch (branchless rewrite needs 37 instructions for `h_pow2i_bl` vs 13 for `h_pow2i`).

