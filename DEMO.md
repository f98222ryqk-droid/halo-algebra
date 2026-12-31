# Browser demo: packed Halo on WebGPU (`demo/index.html`)

One self-contained page, no build step, no external scripts/CDN. It runs the
packed 16-byte Halo number type (WGSL pairs of u32 words, matching
`NEW_MATH_SPEC.md`, `INTREP.md` and `gpu/intrep_impl.inc.c`) on WebGPU compute
shaders next to a plain f32 path in the same shader module, and reports the
hardware timings the sprint is missing (S13).

## What is in the demo

- **Packed ops:** add, sub, mul, div. Every packed WGSL op is branch-free:
  the shader has zero `if`, `for`, `while`, `loop` or `switch`; compares,
  alignment, normalization, rounding and selects use masks and `select()`.
- **f32 ops:** add, sub, mul, div on the same logical input values.
- **Not included yet:** exp, log, sin, cos composites. The four primitives
  were ported and tested first; composites are left for a later step so a
  half-checked composite is not shipped.
- **Inputs:** one input buffer holds the packed and f32 views of the same
  values. Lanes default to 2^20 (1,048,576), selectable 2^16 or 2^18.
- **Timing table:** per op, packed and f32 min/median wall time over 7 runs
  after 2 warmups, lanes/s, cycles/lane, and the packed/f32 ratio. Cycles/lane
  uses a user-entered GPU clock (MHz), because WebGPU does not expose the GPU
  clock; lanes/s and wall time use no assumption.
- **Hardware row:** `navigator.gpu` present/absent, adapter info (vendor,
  architecture, device, description), and device limits, so a number is tied
  to the GPU that produced it.
- **Accuracy panel:** fixed seeded 3,064-pair sample in the same categories as
  the CPU gate (8x8 specials + 3,000 random: zero, subnormal, near-equal,
  cancellation, same-value). Max absolute error, max relative error and exact
  match count per op, for both packed (106-bit) and f32 against f64 references
  computed in JavaScript doubles.
- **No-WebGPU fallback:** if `navigator.gpu` is missing (or no adapter is
  returned), the page says so and a button runs the same packed math in plain
  JavaScript (u32-limb port of the WGSL) with accuracy and JS throughput, so
  the page is not dead.
- **Explanation section:** what the packed number is and what to compare
  (packed vs f32 lanes/s, cycles/lane, ratio, accuracy).

## How to run it

1. Open `demo/index.html` in a WebGPU browser on the target machine (Chrome or
   Edge 113+, or another browser with WebGPU enabled).
2. If the browser hides WebGPU on `file://`, serve the folder from the repo
   root:
   ```
   python3 -m http.server
   ```
   and open `http://localhost:8000/demo/`. WebGPU needs a secure context
   (`https://` or `http://localhost`).
3. On load the page shows the WebGPU row, compiles the shader, runs the
   accuracy check, and runs the timing benchmark. Use the buttons to rerun;
   change lanes or the clock (MHz) and rerun the benchmark to update the
   table.
4. Read: adapter name and limits at the top; accuracy table (packed should be
   exact or within f64 rounding vs the f64 reference, f32 about 1e-7 relative
   on normal-range values); timing table (packed and f32 lanes/s, wall time,
   cycles/lane, packed/f32 ratio). Copy the adapter row and the timing rows to
   record a real-hardware measurement.

## What numbers this adds

- A hardware GPU adapter name and limits tied to the timing (replaces the
  software-lavapipe-only S13 evidence when run on a real GPU).
- Real lanes/s and wall time for packed add/sub/mul/div vs plain f32 on that
  GPU, plus the packed/f32 cost ratio.
- Cycles per lane on real hardware using the user-entered GPU clock, with the
  clock assumption stated.
- On-GPU accuracy check against f64 references on a 3,064-pair sample.

Running it and recording the output in `PERF_ACCOUNTING.md` / `results.json`
is the step that can move S13; the demo itself does not edit criteria or
claim a hardware number before Sanad runs it.

## What was tested here (no GPU browser available in this environment)

1. **JS kernel math vs Python reference:** `python3 tests/demo_port_test.py`
   extracts the kernel from `demo/index.html` and compares against
   `halo.intrep.IntRep` / exact Fractions on the 3,064-pair CPU-gate sample.
   Result: max relative error add 1.232595e-32, sub 1.232595e-32, mul 0,
   div 4.930381e-32; 0 cases over 1e-30; bit-exact vs IntRep 3058/3058/3064/
   1688 (add/sub/div can differ by <=1 ulp, same as the C path); fast f32
   converter matches the BigInt converter; `toDouble` matches the reference f64.
2. **WGSL syntax/semantics and math:** `tests/demo_wgsl_test.py` first checks
   the WGSL text (entries present, 0 `if/for/while/loop/switch`, balanced
   braces). With `wgpu` installed it compiles the shader with naga and runs
   the actual shader on the available adapter (`llvmpipe` / lavapipe, software
   Vulkan, not a hardware GPU), using the same single-input/single-output
   buffer layout and explicit 6-binding layout as the page. Result: WGSL
   packed max relative error add 1.232595e-32, sub 1.232595e-32, mul 0,
   div 4.930381e-32; 0 bad. Command used:
   ```
   pip install --target /tmp/wgpu_pkg wgpu
   PYTHONPATH=/tmp/wgpu_pkg \
   LD_LIBRARY_PATH=$PWD/.gpu/root/usr/lib/x86_64-linux-gnu \
   VK_ICD_FILENAMES=$PWD/.gpu/root/usr/share/vulkan/icd.d/lvp_icd.json \
   XDG_RUNTIME_DIR=$PWD/.gpu python3 tests/demo_wgsl_test.py
   ```
3. **Page JS:** `node --check` on the inline script passes; a mocked-DOM Node
   run exercised the no-WebGPU path (message shown) and the pure-JS fallback
   button (3,064-pair accuracy table and JS throughput rendered; packed
   matches the f64 references exactly on the sample).
4. **Not tested:** the page was not opened in a browser with a hardware GPU
   here. Therefore the browser UI, WebGPU timing loop, mapping/readback in a
   real browser, and hardware numbers are unverified until Sanad runs it.

## Note on the f32 accuracy column

The f32 path uses f32-rounded inputs. Pairs whose f32 input or result falls
outside the f32 range are excluded from the f32 valid count. Max relative
error can show 1 when a tiny nonzero result underflows to f32 zero; on
normal-range results it is about 1e-7. The packed path has a 106-bit mantissa
and a wide exponent, so it does not have this f32 range loss.
