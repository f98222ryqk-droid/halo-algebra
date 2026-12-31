# PERF_ACCOUNTING.md

Compiled with `gcc -O2 -mfma -ffp-contract=off -frandom-seed=halo`; baseline is the same form/grade
with FMA expanded to separate multiply and add. Static depth is the form dependency depth;
estimated live registers is the Ershov tree-register estimate from `cost.py`.

| Primitive | Instr opt | Instr baseline | Static depth (opt/base) | Est. regs (opt/base) | FMA accepted | Branches opt/base |
|---|---:|---:|---|---|---:|---|
| add | 178 | 178 | 1/1 | 2/2 | False | 24/24 |
| mul | 135 | 135 | 1/1 | 2/2 | False | 20/20 |
| fma | 413 | 413 | 2/2 | 2/2 | False | 62/62 |
| div | 963 | 963 | 2/2 | 2/2 | False | 147/147 |
| exp | 986 | 1311 | 1/1 | 1/1 | True | 106/146 |
| log | 2202 | 2202 | 2/2 | 2/2 | False | 173/173 |
| sin | 1507 | 2318 | 1/1 | 1/1 | True | 146/224 |
| cos | 1528 | 2319 | 1/1 | 1/1 | True | 148/224 |
| root_5 | 1833 | 1833 | 1/1 | 1/1 | False | 138/138 |

Notes: `static_depth` is 1 for a single primitive node in both paths; FMA contraction changes the
internal Horner/FMA-chain depth (for exp grade 3: 14 fused steps vs 14 mul+add pairs = 28 dependency steps).
The table reports the form-level depth as asked; branch counts per helper are in `BRANCH_AUDIT.md`.
The guardrail gate rejects any fused rewrite whose measured compiled instruction count is not strictly lower.

## Helper instruction counts (same audit as BRANCH_AUDIT.md)

| Helper | Instructions | Branches |
|---|---:|---:|
| `h_pow2i` | 13 | 1 |
| `h_sc` | 14 | 2 |
| `h_norm` | 112 | 18 |
| `h_from_double` | 33 | 4 |
| `h_to_double` | 33 | 4 |
| `h_add` | 184 | 25 |
| `h_mul` | 141 | 21 |
| `h_fma` | 260 | 40 |
| `h_div` | 849 | 127 |
| `h_abs` | 13 | 0 |
| `h_sel` | 8 | 0 |
| `h_pow2i_bl` | 37 | 0 |
| `h_sc_bl` | 46 | 0 |
| `h_frexp_bl` | 52 | 0 |
| `h_norm_bl` | 266 | 0 |
| `h_add_bl` | 416 | 0 |
| `h_sub_bl` | 434 | 0 |
| `h_exp` | 986 | 106 |
| `h_log` | 2250 | 223 |
| `h_sin` | 1532 | 147 |
| `h_cos` | 1552 | 149 |
| `h_root2` | 2054 | 218 |
| `h_root5` | 1826 | 138 |

## Sample scene byte accounting

Scene: BRDF terms + spring step + material constants, 3 variables. It contains 25 unique constant nodes.

| Encoding | Bytes |
|---|---:|
| Halo form JSON (`halo.serialize.dumps`) | 2471 |
| Halo form JSON + zlib level 9 | 542 |
| Plain f32 constants only (25 x 4 B) | 100 |
| Plain f64 constants only (25 x 8 B) | 200 |

The Halo encoding includes the expression structure, not only constants; the plain f32/f64 rows are
the raw constant payloads of the same scene. Ratios are reported without hiding that the Halo JSON
is larger than the raw constant payload if it is.


## Browser WebGPU demo (`demo/index.html`)

A self-contained WebGPU page ports the packed 16-byte type to WGSL pairs of
u32 words (branch-free add/sub/mul/div) next to a plain f32 path. It reports
adapter name and limits, lanes/s, wall time, cycles/lane (with a user-entered
clock) and the packed/f32 ratio on the same input buffer, plus a 3,064-pair
accuracy check against f64 references. See `DEMO.md` for how to run it and
what numbers it adds. It was validated in software (WGSL executed via
wgpu-native/naga on lavapipe; max relative error 1.23e-32 / 1.23e-32 / 0 /
4.93e-32, 0 bad), not in a hardware-GPU browser here.

## Real-hardware results (Apple GPU, WebGPU via Metal)

Sanad ran `demo/index.html` on real hardware: Apple GPU, WebGPU via Metal.

- Adapter info: `description=apple`, `device=apple`, `vendor=apple`,
  `architecture=apple` (WebGPU via Metal).
- Device limits, as measured from the page on Sanad's Mac (these are the
  device limits WebGPU reported):

  | Limit | Value |
  |---|---:|
  | `maxComputeWorkgroupsPerDimension` | 65535 |
  | `maxComputeInvocationsPerWorkgroup` | 256 |
  | `maxComputeWorkgroupSizeX` | 256 |
  | `maxComputeWorkgroupSizeY` | 256 |
  | `maxComputeWorkgroupSizeZ` | 64 |
  | `maxStorageBufferBindingSize` | 134217728 |
  | `maxBufferSize` | 268435456 |
  | `minStorageBufferOffsetAlignment` | 256 |
  | `maxStorageBuffersPerShaderStage` | 8 |
- Lanes: 1,048,576 (2^20).

Accuracy on the same 3,064-pair seeded sample against f64 references
(packed 106-bit path):

| Op | Exact matches | Max abs error | Max rel error |
|---|---:|---:|---:|
| add | 3064/3064 | 0 | 0 |
| sub | 3064/3064 | 0 | 0 |
| mul | 3064/3064 | 0 | 0 |
| div | 2756/2756 | 0 | 0 |

f32 on the same sample shows the expected overflow and underflow exclusions
(fewer valid pairs than the packed path).

Timing (attempt 5, recorded 2026-12-31): Apple GPU, WebGPU via Metal,
lanes = 4,194,304, 1 warmup, 5 windows, clock entered for cycles/lane =
1000 MHz. The work check passed 64/64 lanes on all four ops and both paths,
so these timing numbers are verified.

| Op | Path | iters | Min ms/dispatch | Median ms/dispatch | lanes/s (min window) | cycles/lane (min) | packed/f32 time ratio |
|---|---|---:|---:|---:|---:|---:|---:|
| add | packed | 2 | 5.435 | 5.538 | 1.544e9 | 0.6479 | 2.65 |
| add | f32 | 2 | 2.049 | 2.075 | 4.094e9 | 0.2443 | |
| sub | packed | 2 | 5.430 | 5.611 | 1.545e9 | 0.6473 | 2.68 |
| sub | f32 | 2 | 2.024 | 2.105 | 4.144e9 | 0.2413 | |
| mul | packed | 2 | 5.860 | 5.860 | 1.431e9 | 0.6986 | 2.79 |
| mul | f32 | 2 | 2.101 | 2.110 | 3.993e9 | 0.2504 | |
| div | packed | 1 | 12.44 | 12.57 | 3.372e8 | 2.966 | 6.24 |
| div | f32 | 1 | 1.992 | 2.114 | 2.106e9 | 0.4749 | |

Result: on this Apple GPU the packed path is 2.65x to 2.79x slower per lane
than plain f32 for add/sub/mul and 6.24x slower for div. The earlier
cheaper-cycles claim (0.153x to 0.537x) was against the old Halo pair path in
software, not against f32. The accuracy table above was taken on the same GPU
and confirms 3064/3064 exact for add/sub/mul and 2756/2756 exact for div, max
error 0. This is one Apple GPU result only; it is not a claim about other
GPUs or a general speed win.

Attempts 1 to 4 are all not recorded (attempt 1 was quantized to 1 ms, with a
reading of 0 ms for f32; attempt 2 used a 1 ms clock that never advanced
across 200,000 repeats; attempt 3 counted 200,000 repeats per batch and
reported 53 trillion lanes/s, which is impossible, so the work was not
executed as counted; attempt 4 showed WORK NOT EXECUTED 0/64 on all ops and
both paths, caused by 65,536 workgroups of 64 lanes going over the 65,535
`maxComputeWorkgroupsPerDimension` limit so every submit was rejected; fixed
by 128-lane workgroups (32,768 workgroups at 4,194,304 lanes), a limit check
before submit, a validation error scope around pipeline creation and the
first dispatch, a 200 cap on iters and inputs in [0.75, 1.25] with b > 0 so
chains stay finite).
