# GRADE1_HALO.md

Grade-1 halo: `H1 = { double hi; float lo; }` — one double high part plus one f32 correction term. It has no second double. 
The grade-1 elementary polynomials use the grade-1 degree in `NEW_MATH_SPEC.md` (exp degree 6, sin degree 7, cos degree 8).

Command: `python3 tools/grade1_bench.py`.

Accuracy claim: **f32-class**, mixed max relative error `|v-ref|/max(1,|ref|) <= 1e-6` on the stated domain. 
Measured max H1 error: **3.12e-07**. Gate met: **True**.

| Op | H1 instr | f32 instr | Instr ratio H1/f32 | H1 cycles/lane | f32 cycles/lane | Cycle ratio | H1 max error | f32 max error |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| add | 16 | 3 | 5.33x | 10.76 | 0.92 | 11.66x | 0 | 1.12e-07 |
| mul | 15 | 3 | 5.00x | 5.52 | 1.01 | 5.45x | 0 | 1.55e-07 |
| div | 18 | 3 | 6.00x | 11.53 | 3.17 | 3.63x | 0 | 1.48e-07 |
| exp | 51 | 2 | 25.50x | 21.11 | 8.47 | 2.49x | 1.61e-07 | 2.92e-07 |
| sin | 56 | 2 | 28.00x | 15.77 | 11.34 | 1.39x | 3.12e-07 | 2.41e-07 |

CPU: AMD Ryzen 7 3800X; scalar loops, `-fno-tree-vectorize`, TSC reference cycles per lane, best of 5 trials.
The f32 reference uses ordinary float arithmetic and libm `expf`/`sinf`.
Note on instruction ratios for exp/sin: the f32 probe counts only the libm `call` (2 instructions); the libm work is hidden, while H1 inlines the grade-1 polynomial (51 and 56 instructions). Cycle ratios include the real libm call time.


## GPU lanes per second (software Vulkan / lavapipe, not hardware GPU)

Device: llvmpipe (LLVM 20.1.2, 256 bits). Lanes: 1000000, reps: 3. Command: `python3 tools/g1_gpu_bench.py`.

| Op | H1 lanes/s | f32 lanes/s | f32/H1 speed ratio | H1 status | f32 status |
|---|---:|---:|---:|---|---|
| add | 8.864e+07 | 2.134e+08 | 2.41x | OK | OK |
| mul | 1.776e+08 | 2.721e+08 | 1.53x | OK | OK |
| div | 1.773e+08 | 2.708e+08 | 1.53x | OK | OK |
| exp | 1.516e+08 | 3.434e+08 | 2.27x | OK | OK |
| sin | 1.647e+08 | 3.273e+08 | 1.99x | OK | OK |

