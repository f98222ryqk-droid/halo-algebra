# GPU_OR_LANES.md

## Result label

**Software Vulkan (lavapipe), not a hardware GPU.** The Vulkan device is Mesa llvmpipe/lavapipe running on the CPU.

## Commands

The project-local Mesa/Vulkan toolchain was extracted under `.gpu/root` from Ubuntu 24.04 packages (`mesa-vulkan-drivers`, `libvulkan1`, `libvulkan-dev`, `glslang-tools`, `vulkan-tools`, plus libraries).
Reproduce:

```bash
python3 tools/gpu_bench.py --lanes 1000000 --reps 3
```

The tool writes `gpu/halo_dd.comp` and `gpu/halo_f32.comp`, compiles them with `glslangValidator -V` to SPIR-V, compiles `gpu/halo_vk_bench.c`, and runs the dispatches.

## Driver and dispatch

- Device: `llvmpipe (LLVM 20.1.2, 256 bits)`
- Driver: `llvmpipe` / `Mesa 25.2.8-0ubuntu0.24.04.5 (LLVM 20.1.2)`
- Vulkan API: `1.4.318`
- Lanes per dispatch: **1000000**, local size 64, workgroups 15625
- reps: warmup 1 small dispatch, then 3 timed dispatches; median reported.

## Raw numbers

| Mode | Op | Lanes | Median wall time (s) | Lanes/sec | Finite outputs | Status |
|---|---|---:|---:|---:|---:|---|
| dd | 0 | 1000000 | 0.014287 | 6.999e+07 | 1000000/1000000 | OK |
| dd | 1 | 1000000 | 0.010410 | 9.606e+07 | 1000000/1000000 | OK |
| dd | 2 | 1000000 | 0.036484 | 2.741e+07 | 1000000/1000000 | OK |
| dd | 3 | 1000000 | 0.125426 | 7.973e+06 | 1000000/1000000 | OK |
| dd | 4 | 1000000 | 0.156709 | 6.381e+06 | 1000000/1000000 | OK |
| f32 | 0 | 1000000 | 0.002743 | 3.646e+08 | 1000000/1000000 | OK |
| f32 | 1 | 1000000 | 0.003020 | 3.311e+08 | 1000000/1000000 | OK |
| f32 | 2 | 1000000 | 0.003800 | 2.632e+08 | 1000000/1000000 | OK |
| f32 | 3 | 1000000 | 0.004086 | 2.448e+08 | 1000000/1000000 | OK |
| f32 | 4 | 1000000 | 0.003719 | 2.689e+08 | 1000000/1000000 | OK |

Per-run raw times (seconds):

```
dd op=0 times=[0.014093, 0.014287, 0.014837] sample=0.625 0 2
dd op=1 times=[0.010096, 0.01041, 0.011148] sample=0.75 0 1
dd op=2 times=[0.03521, 0.036484, 0.038788] sample=0.75 0 1
dd op=3 times=[0.122136, 0.125426, 0.132104] sample=0.56021113379225818 0 3
dd op=4 times=[0.144753, 0.156709, 0.163362] sample=0.99749498660405445 0 0
f32 op=0 times=[0.002571, 0.002743, 0.002957] sample=2.5
f32 op=1 times=[0.002906, 0.00302, 0.003285] sample=1.5
f32 op=2 times=[0.003359, 0.0038, 0.004462] sample=1.5
f32 op=3 times=[0.002484, 0.004086, 0.00453] sample=4.48168898
f32 op=4 times=[0.003689, 0.003719, 0.003742] sample=0.997494996
```

The DD kernels use the same branchless helpers (`h_add_bl`, `h_norm_bl`, `h_frexp_bl`, `h_pow2i_bl`, `h_sc_bl`, plus branchless mul/div/exp/sin built on them). The f32 kernels use ordinary GLSL float arithmetic and built-in `exp`/`sin` as the cost reference. First-lane samples in the raw output match the known lane-0 inputs: add 2.5, mul 1.5, div 1.5, exp(1.5)=4.481689, sin(1.5)=0.997495.
These are wall-clock timings of software Vulkan on this CPU; they are not hardware GPU timings.

## CPU lane-divergence benchmark (part 2)

CPU: AMD Ryzen 7 3800X (AVX2 only; no AVX-512). Command: `python3 tools/lane_bench.py`.
Compiled with `gcc -O3 -mavx2 -mfma -ffp-contract=off -frandom-seed=halo`.
The branchy path calls the default scalar `h_add` for 8 lanes at a time; the branchless path uses explicit AVX2 intrinsics (`h_add_bl` logic over two 4-lane `__m256d`/`__m256i` vectors) for 8 lanes at a time. Timing uses `__rdtsc` reference cycles (TSC), best of 7 trials, 2000 batches of 8 lanes per trial; reported as cycles per lane. Outputs were checked against scalar `h_add_bl` and `h_add` (0 mismatches).

| Lane input | Branchy scalar cycles/lane | Branchless AVX2 cycles/lane | Mismatches |
|---|---:|---:|---:|
| uniform | 61.23 | 45.92 | 0 |
| mixed | 46.86 | 45.92 | 0 |

Uniform: all 8 lanes have the same exponent and sign. Mixed: all 8 lanes in each vector have different cases (zero A, zero B, equal exponents, far-gap A bigger, far-gap B bigger, cancellation, close exponents, different exponents).

Result: branchless AVX2 wins the uniform case by 25.0% fewer cycles/lane; on the mixed case the branchy path is 2.0% faster because zero/far-gap lanes take early exits and the repeating lane pattern is predictable, while the branchless AVX2 cost stays flat. This is a CPU measurement, not a GPU warp measurement.

