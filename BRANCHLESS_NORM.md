# BRANCHLESS_NORM.md

Rebuilt branchless normalization and add, measured with `python3 tools/branchless_norm.py 10000000`.

## Before and after (objdump instructions / branches)

Same flags as production: `gcc -O2 -mfma -ffp-contract=off -frandom-seed=halo`.

| Helper | Branchy default | Old branchless | New branchless | Target | Result |
|---|---:|---:|---:|---:|---|
| `h_sc_bl` (bit-level scale) | 14 / 2 (`h_sc`) | 46 / 0 | **26 / 0** | 0 branches | branches met; more instructions than `h_sc` |
| `h_frexp_bl` (lean bit frexp) | inlined in `h_norm` | 52 / 0 | **49 / 0** (standalone probe; 47 / 0 audited wrapper) | 0 branches | branches met |
| `h_norm_bl` | 112 / 18 | 266 / 0 | **138 / 0** | < 112 instr, 0 branches | **not met**: 138 > 112 |
| `h_add_bl` | 184 / 25 | 416 / 0 | **274 / 0** | <= 184 instr, 0 branches | **not met**: 274 > 184 |

Best 0-branch `h_norm_bl`: **138 instructions, 0 branches**. Best 0-branch `h_add_bl`: **274 instructions, 0 branches**.

## Rebuild details

- Scaling is rebuilt from the bit level: read the double as `uint64_t` with `memcpy`, shift out the exponent field, add the bias, and clamp with masks/selects (`h_sc_bl`, 26/0). No branch and no `ldexp` call.
- `h_frexp_bl` reads the exponent field, detects subnormals with masks, shifts with `clz`, and selects with bit masks.
- `h_norm_bl` inlines the full normalization stream with `h_sc_bl`, `h_frexp_bl` and error-free two-sum/two-prod steps; it executes every path in one branchless stream.
- `h_add_bl` composes `h_norm_bl` with the add path.

## Exact reason 112 / 184 were not beaten

The branchy 112-instruction `h_norm` uses two libm `frexp` calls. `objdump` counts each `call` as one instruction, while the hidden libm work and its internal branches are not counted. The branchy routine also short-circuits zero and cancellation cases. A 0-branch version cannot hide work behind a `call`: it must inline the full subnormal/exponent normalization and run every path. That inlined stream costs 138 instructions, so 138 > 112 under this count. The same effect applies to `h_add`: `h_norm_bl` alone is 138, which leaves only 46 instructions to stay at or below 184; the full branchless add is 274.

## Half-measure (remove branches one at a time, measure each)

Every step that removed branches also increased compiled instructions, so guardrail 3 rejects it. None was made default.

| Step | Result (instructions / branches) | Delta | Decision |
|---|---:|---|---|
| `h_norm` | 112 / 18 | baseline | default kept |
| `h_norm` with `h_sc` -> `h_sc_bl` | 145 / 14 | branches -4, instructions +33 | rejected by guardrail 3 |
| `h_norm` with `frexp` -> `h_frexp_bl` | 174 / 17 | branches -1, instructions +62 | rejected by guardrail 3 |
| `h_add` | 184 / 25 | baseline | default kept |
| `h_add` with `h_norm` -> `h_norm_bl` only | 209 / 6 | branches -19, instructions +25 | rejected by guardrail 3 |
| `h_add` with `h_sc_bl` + `h_norm_bl` | 209 / 6 | branches -19, instructions +25 | rejected by guardrail 3 |

## Correctness test: 10,000,000 mixed cases

`python3 tools/branchless_norm.py 10000000` compares exact H bits of `h_norm_bl` and `h_add_bl` against the branchy defaults.

Result: `N 10000000`, `NORM_BAD 0`, `ADD_BAD 0`. All 10 categories report 0 mismatches: random, signed zeros, subnormals, huge raw, tiny raw, exact cancellation, near cancellation, equal exponents, huge/tiny exponents, and mixed.

## Effect on S01 / S03 / S13

No criterion moved. S01, S03 and S13 stay partial because guardrail 3 keeps the branchy defaults: the best 0-branch norm and add still cost more instructions than the defaults, and the default path keeps lane-data-dependent branches. GPU timing remains software Vulkan (lavapipe), not a hardware GPU. The older DD GPU shader path was not rebuilt with these lean helpers; the new grade-1 GPU path is in `GRADE1_HALO.md`.
