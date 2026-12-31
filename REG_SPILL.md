# Register and spill measurement (W15)

Measured from `gcc` disassembly and `-fstack-usage` at `-O2` and `-O3` (probe wrapper plus one-level callees).
GP liveness excludes `rsp` and `rip`. Stack bytes are per call from the compiler's `.su` file.
Store-forward pairs count a stack store followed by a same-offset stack load within 12 instructions.

| Probe | Opt | Probe stack bytes | Max stack bytes | Spill stores | Spill loads | Store-forward pairs | Max live regs | Regs used |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `i_add` | -O2 | 16 | 56 | 1 | 2 | 0 | 15 | 16 |
| `i_add` | -O3 | 16 | 56 | 1 | 2 | 0 | 15 | 16 |
| `i_sub` | -O2 | 16 | 56 | 1 | 2 | 0 | 15 | 16 |
| `i_sub` | -O3 | 16 | 56 | 1 | 2 | 0 | 15 | 16 |
| `i_mul` | -O2 | 16 | 56 | 3 | 3 | 0 | 15 | 16 |
| `i_mul` | -O3 | 16 | 56 | 3 | 3 | 0 | 15 | 16 |
| `i_div` | -O2 | 16 | 56 | 2 | 3 | 1 | 14 | 16 |
| `i_div` | -O3 | 16 | 56 | 2 | 3 | 1 | 14 | 16 |
| `i_recip` | -O2 | 16 | 16 | 2 | 2 | 1 | 15 | 16 |
| `i_recip` | -O3 | 16 | 16 | 2 | 2 | 1 | 14 | 16 |
| `i_fma` | -O2 | 16 | 16 | 5 | 5 | 0 | 15 | 16 |
| `i_fma` | -O3 | 16 | 16 | 5 | 5 | 0 | 15 | 16 |
| `i_abs` | -O2 | 8 | 8 | 0 | 0 | 0 | 4 | 4 |
| `i_abs` | -O3 | 8 | 8 | 0 | 0 | 0 | 4 | 4 |
| `i_sel` | -O2 | 8 | 8 | 0 | 0 | 0 | 4 | 4 |
| `i_sel` | -O3 | 8 | 8 | 0 | 0 | 0 | 4 | 4 |
| `i_cmp` | -O2 | 8 | 8 | 0 | 0 | 0 | 7 | 7 |
| `i_cmp` | -O3 | 8 | 8 | 0 | 0 | 0 | 7 | 7 |
| `h_exp` | -O2 | 48 | 48 | 0 | 0 | 0 | 14 | 15 |
| `h_exp` | -O3 | 48 | 48 | 0 | 0 | 0 | 14 | 15 |
| `h_log` | -O2 | 32 | 32 | 0 | 0 | 0 | 12 | 13 |
| `h_log` | -O3 | 32 | 32 | 0 | 0 | 0 | 12 | 13 |
| `h_sin` | -O2 | 56 | 56 | 4 | 4 | 0 | 15 | 16 |
| `h_sin` | -O3 | 56 | 56 | 4 | 4 | 0 | 15 | 16 |
| `h_cos` | -O2 | 56 | 56 | 4 | 4 | 0 | 15 | 16 |
| `h_cos` | -O3 | 56 | 56 | 4 | 4 | 0 | 15 | 16 |
| `h_sqrt` | -O2 | 80 | 80 | 5 | 7 | 1 | 15 | 16 |
| `h_sqrt` | -O3 | 80 | 80 | 5 | 7 | 1 | 15 | 16 |
| `h_root5` | -O2 | 112 | 112 | 25 | 27 | 17 | 15 | 16 |
| `h_root5` | -O3 | 112 | 112 | 25 | 27 | 17 | 15 | 16 |
| `h_falloff` | -O2 | 144 | 144 | 17 | 15 | 1 | 15 | 16 |
| `h_falloff` | -O3 | 144 | 144 | 17 | 15 | 1 | 15 | 16 |

**Enforceable bound:** no packed probe exceeds **144 stack bytes per call**, **15 live GP registers**, **52 spill load/store ops**, or **17 store-forwarding pairs** at `-O2` or `-O3`. These are measured ceilings, not architectural limits.
