# BRANCH_AUDIT.md

Disassembly-derived counts from `objdump -d` after `gcc -O2/-O3 -mfma -ffp-contract=off -frandom-seed=halo -c`.
The default path is the packed 16-byte integer type `I={uint64_t hi, lo;}`; every composite probe includes the packed graded helpers.
Unconditional call setup, exponent bookkeeping, status masking and address arithmetic are not value branches.
No conditional branch instruction remains in any packed helper or composite probe at -O2 or -O3.

## Packed default: branches and instructions per op

| Probe | -O2 instr | -O2 branches | -O3 instr | -O3 branches |
|---|---:|---:|---:|---:|
| `i_add` | 240 | 0 | 240 | 0 |
| `i_mul` | 102 | 0 | 102 | 0 |
| `i_div` | 227 | 0 | 227 | 0 |
| `i_abs` | 5 | 0 | 5 | 0 |
| `i_sel` | 4 | 0 | 4 | 0 |
| `i_cmp` | 30 | 0 | 30 | 0 |
| `i_recip` | 229 | 0 | 229 | 0 |
| `h_exp` | 717 | 0 | 717 | 0 |
| `h_log` | 906 | 0 | 906 | 0 |
| `h_sin` | 873 | 0 | 873 | 0 |
| `h_cos` | 883 | 0 | 883 | 0 |
| `h_sqrt` | 835 | 0 | 835 | 0 |
| `h_div` | 227 | 0 | 227 | 0 |
| `h_root5` | 1084 | 0 | 1136 | 0 |
| `h_falloff` | 1732 | 0 | 1733 | 0 |

## Remaining branches in the packed default path

None. Every packed primitive and composite probe has 0 branch instructions at -O2 and -O3.
The legacy H pair helpers remain in the source only for the before/after comparison and opt-in audits; `compile_backend` uses the packed I path by default.

## Opt-in early-exit experiment (guardrail 3, not default)

The W13 experiment adds a tolerance branch on `F(x)*(x-c)` in `compile_backend(..., early_exit=True)`. It was measured off/on on the same three shapes; guardrail 3 rejects it as default because instruction count rises.

| Shape | Off (instr, branches) | On (instr, branches) | Decision |
|---|---:|---:|---|
| `exp(x)+x^2` | 1126, 0 | 1211, 1 | rejected as default by guardrail 3 (instructions increase); opt-in only |
| `exp(x^2)` | 1118, 0 | 1202, 1 | rejected as default by guardrail 3 (instructions increase); opt-in only |
| `x^3+exp(x)` | 1132, 0 | 1217, 1 | rejected as default by guardrail 3 (instructions increase); opt-in only |

The default branch list stays empty; the opt-in branch count is 1 and the off count is 0.

## Legacy H appendix (not the default path)

| Helper | Instructions | Branch instructions | Classification | Why / sites |
|---|---:|---:|---|---|
| `h_pow2i` | 13 | 1 | data-dependent legacy branch | one remaining jg branch for k > 1023 exponent clamp (lane exponent); low clamp is cmov |
| `h_sc` | 14 | 2 | data-dependent legacy branch | k < -1022 / k > 1023 shift clamps (depends on lane exponent gap) |
| `h_norm` | 112 | 18 | data-dependent legacy branch | zero-result checks, cancellation promotion, frexp normalization path (lane value) |
| `h_from_double` | 33 | 4 | data-dependent legacy branch | x == 0 shortcut (lane value) |
| `h_to_double` | 33 | 4 | data-dependent legacy branch | zero / exponent > 1023 / exponent < -1022 clamps (lane value) |
| `h_add` | 184 | 25 | data-dependent legacy branch | zero shortcuts, exponent ordering big/small, gap > 1022 drop (lane exponents) |
| `h_mul` | 141 | 21 | data-dependent legacy branch | zero-operand shortcut (lane value) |
| `h_fma` | 260 | 40 | data-dependent legacy branch | zero shortcuts, exponent ordering, gap > 1022 cut (lane values/exponents) |
| `h_div` | 849 | 127 | data-dependent legacy branch | zero-denominator shortcut (lane value); residual steps are fixed/unrolled |
| `h_abs` | 13 | 0 | branchless | no branch instruction in the compiled probe |
| `h_sel` | 8 | 0 | branchless | no branch instruction in the compiled probe |
| `h_pow2i_bl` | 37 | 0 | branchless | no branch instruction in the compiled probe |
| `h_sc_bl` | 26 | 0 | branchless | no branch instruction in the compiled probe |
| `h_frexp_bl` | 47 | 0 | branchless | no branch instruction in the compiled probe |
| `h_norm_bl` | 138 | 0 | branchless | no branch instruction in the compiled probe |
| `h_add_bl` | 274 | 0 | branchless | no branch instruction in the compiled probe |
| `h_sub_bl` | 289 | 0 | branchless | no branch instruction in the compiled probe |
| `h_exp` | 986 | 106 | data-dependent legacy branch | inherits legacy DD helper branches |
| `h_log` | 2250 | 223 | data-dependent legacy branch | inherits legacy DD helper branches |
| `h_sin` | 1532 | 147 | data-dependent legacy branch | inherits legacy DD helper branches |
| `h_cos` | 1552 | 149 | data-dependent legacy branch | inherits legacy DD helper branches |
| `h_root2` | 2054 | 218 | data-dependent legacy branch | inherits legacy DD helper branches |
| `h_root5` | 1826 | 138 | data-dependent legacy branch | inherits legacy DD helper branches |

These legacy H branches are not emitted by `compile_backend`; they are listed so the comparison is complete.

## Guardrail-3 branch-rewrite experiments (legacy reference)

| Rewrite | Old (instr, branches) | New (instr, branches) | Decision |
|---|---:|---:|---|
| h_pow2i branchless mask/select | 13, 1 | 37, 0 | rejected as default: 0 branches but 37 > 13 instructions (guardrail 3); shipped opt-in as h_pow2i_bl |
| h_sc branchless bit-level scale | 14, 2 | 26, 0 | rejected as default: 0 branches but 26 > 14 instructions; shipped opt-in as h_sc_bl |
| h_norm branchless normalization | 112, 18 | 138, 0 | rejected as default: 0 branches but 138 > 112 instructions; best 0-branch norm; shipped opt-in as h_norm_bl |
| h_add branchless add | 184, 25 | 274, 0 | rejected as default: 0 branches but 274 > 184 instructions; shipped opt-in as h_add_bl |
| h_sub branchless sub | 159, 25 | 289, 0 | rejected as default: 0 branches but 289 > 159 instructions; shipped opt-in as h_sub_bl |
| h_norm half-measure: h_sc -> h_sc_bl | 112, 18 | 145, 14 | rejected by guardrail 3: branches 18 -> 14 but instructions 112 -> 145 |
| h_norm half-measure: frexp -> lean bit frexp | 112, 18 | 174, 17 | rejected by guardrail 3: branches 18 -> 17 but instructions 112 -> 174 |
| h_add half-measure: h_norm -> h_norm_bl only | 184, 25 | 209, 6 | rejected by guardrail 3: branches 25 -> 6 but instructions 184 -> 209 |
| h_add half-measure: h_sc_bl + h_norm_bl | 184, 25 | 209, 6 | rejected by guardrail 3: branches 25 -> 6 but instructions 184 -> 209 |
| h_pow2i ternary clamp | 15, 2 | 13, 1 | accepted: 13 < 15 instructions and 1 < 2 branches; remaining jg is data-dependent |
