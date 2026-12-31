#!/usr/bin/env python3
"""Validate the WGSL in demo/index.html and, if wgpu-native is importable,
run the actual shader on the available adapter (software Vulkan/lavapipe here)
and compare the packed outputs with the Python reference / exact Fractions.

WGSL syntax/branch-free checks always run. GPU execution is optional:
  PYTHONPATH=/tmp/wgpu_pkg python3 tests/demo_wgsl_test.py
Uses the repo's lavapipe ICD when present.
"""
from __future__ import annotations

from fractions import Fraction
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tests.demo_port_test import make_pairs, OPS  # noqa: E402
from halo.intrep import IntRep  # noqa: E402

ENTRY = {
    "add": ("packed_add", "f32_add"),
    "sub": ("packed_sub", "f32_sub"),
    "mul": ("packed_mul", "f32_mul"),
    "div": ("packed_div", "f32_div"),
}


def extract_wgsl() -> str:
    text = open(os.path.join(ROOT, "demo", "index.html"), encoding="utf-8").read()
    m = re.search(r'<script type="wgsl" id="wgsl-src">(.*?)</script>', text, re.S)
    assert m, "wgsl script block not found in demo/index.html"
    return m.group(1)


def syntax_checks(wgsl: str) -> None:
    assert "fn iAdd" in wgsl and "fn iSub" in wgsl and "fn iMul" in wgsl and "fn iDiv" in wgsl
    for ep in ("packed_add", "packed_sub", "packed_mul", "packed_div",
               "f32_add", "f32_sub", "f32_mul", "f32_div"):
        assert f"fn {ep}(" in wgsl, ep
    # The packed math helpers stay branch-free. The compute entry points add
    # one `for` loop over params.iters as the timing harness (serial repeat).
    code = re.sub(r"//[^\n]*", "", wgsl)
    marker = "@group(0) @binding(0)"
    assert marker in code, "binding section not found"
    helpers, entries = code.split(marker, 1)
    bad = re.findall(r"\b(if|for|while|loop|switch)\b", helpers)
    assert not bad, f"forbidden control flow in WGSL helpers: {bad}"
    assert "params: Params" in entries and "@binding(6)" in entries
    assert entries.count("@compute @workgroup_size(128)") == 8, "entry workgroup size 128"
    assert "@workgroup_size(64)" not in entries, "stale workgroup size 64"
    assert entries.count("for (var k = 0u; k < params.iters; k = k + 1u)") == 8, "entry iters loops"
    assert not re.findall(r"\b(while|loop|switch)\b", entries), "entry points must only use for"
    assert code.count("(") == code.count(")"), "unbalanced parentheses"
    assert code.count("{") == code.count("}"), "unbalanced braces"
    print("WGSL text checks: entries present, helpers 0 if/for/while/loop/switch, 8 iters loops, workgroup_size(128), binding 6 uniform, balanced braces.")


def unpack_words(words) -> Fraction:
    hi0, hi1, lo0, lo1 = [int(w) for w in words]
    if (hi0 | hi1 | lo0 | lo1) == 0:
        return Fraction(0)
    sign = (hi1 >> 30) & 1
    e = ((hi1 >> 10) & 0xFFFFF) - 524288
    m = (lo0 | (lo1 << 32)) | ((hi0 & 0xFFFFFFFF) | ((hi1 & 0x3FF) << 32)) << 64
    v = Fraction(m, 1 << 106) * (Fraction(2) ** e)
    return -v if sign else v


def f32_bits(x: float) -> int:
    try:
        return struct.unpack("<I", struct.pack("<f", x))[0]
    except OverflowError:
        return 0xFF800000 if x < 0 else 0x7F800000


def main() -> int:
    wgsl = extract_wgsl()
    syntax_checks(wgsl)
    try:
        import wgpu  # type: ignore
    except Exception as exc:
        print("wgpu not importable; skipped GPU execution:", exc)
        print("RESULT: WGSL_TEXT_CHECKS_ONLY")
        return 0

    adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
    if adapter is None:
        print("no adapter; skipped GPU execution")
        print("RESULT: WGSL_TEXT_CHECKS_ONLY")
        return 0
    info = adapter.info
    print("adapter:", dict(info) if hasattr(info, "keys") else info)
    device = adapter.request_device_sync()
    shader = device.create_shader_module(code=wgsl)
    bgl = device.create_bind_group_layout(entries=[
        {"binding": 0, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": "read-only-storage"}},
        {"binding": 1, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": "read-only-storage"}},
        {"binding": 2, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": "read-only-storage"}},
        {"binding": 3, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": "read-only-storage"}},
        {"binding": 4, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": "storage"}},
        {"binding": 5, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": "storage"}},
        {"binding": 6, "visibility": wgpu.ShaderStage.COMPUTE, "buffer": {"type": "uniform"}},
    ])
    layout = device.create_pipeline_layout(bind_group_layouts=[bgl])
    pipes = {}
    for op in OPS:
        pe, fe = ENTRY[op]
        pipes[op] = (
            device.create_compute_pipeline(layout=layout, compute={"module": shader, "entry_point": pe}),
            device.create_compute_pipeline(layout=layout, compute={"module": shader, "entry_point": fe}),
        )

    pairs = make_pairs()
    n = len(pairs)
    assert n == 3064
    padded = ((n + 127) // 128) * 128
    pa = bytearray(padded * 16)
    pb = bytearray(padded * 16)
    fa = bytearray(padded * 4)
    fb = bytearray(padded * 4)
    for i in range(padded):
        a, b = pairs[i] if i < n else (1.0, 1.0)
        ia, ib = IntRep.from_double(a), IntRep.from_double(b)
        for buf, v in ((pa, ia), (pb, ib)):
            struct.pack_into("<IIII", buf, i * 16,
                             v.hi & 0xFFFFFFFF, (v.hi >> 32) & 0xFFFFFFFF,
                             v.lo & 0xFFFFFFFF, (v.lo >> 32) & 0xFFFFFFFF)
        struct.pack_into("<I", fa, i * 4, f32_bits(a))
        struct.pack_into("<I", fb, i * 4, f32_bits(b))
    # f32-rounded values for the f32 reference check.
    fa_val = list(struct.unpack(f"<{padded}f", fa))
    fb_val = list(struct.unpack(f"<{padded}f", fb))

    # Same single-input / single-output buffer layout with aligned sections
    # as demo/index.html (offsets are multiples of minStorageBufferOffsetAlignment).
    ALIGN = 256
    def align_up(n):
        return ((n + ALIGN - 1) // ALIGN) * ALIGN
    pbytes = padded * 16
    fbytes = padded * 4
    offPB = align_up(pbytes)
    offFA = align_up(offPB + pbytes)
    offFB = align_up(offFA + fbytes)
    in_size = align_up(offFB + fbytes)
    offFO = align_up(pbytes)
    out_size = align_up(offFO + fbytes)
    in_ab = bytearray(in_size)
    in_ab[0:pbytes] = pa
    in_ab[offPB:offPB + pbytes] = pb
    in_ab[offFA:offFA + fbytes] = fa
    in_ab[offFB:offFB + fbytes] = fb
    input_buf = device.create_buffer_with_data(data=bytes(in_ab), usage=wgpu.BufferUsage.STORAGE)
    params_buf = device.create_buffer_with_data(data=struct.pack("<IIII", 1, 0, 0, 0),
                                                usage=wgpu.BufferUsage.UNIFORM)
    out_ab = bytearray(out_size)
    output_buf = device.create_buffer_with_data(data=bytes(out_ab),
                                                usage=wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_SRC)
    bg = device.create_bind_group(layout=bgl, entries=[
        {"binding": 0, "resource": {"buffer": input_buf, "offset": 0, "size": pbytes}},
        {"binding": 1, "resource": {"buffer": input_buf, "offset": offPB, "size": pbytes}},
        {"binding": 2, "resource": {"buffer": input_buf, "offset": offFA, "size": fbytes}},
        {"binding": 3, "resource": {"buffer": input_buf, "offset": offFB, "size": fbytes}},
        {"binding": 4, "resource": {"buffer": output_buf, "offset": 0, "size": pbytes}},
        {"binding": 5, "resource": {"buffer": output_buf, "offset": offFO, "size": fbytes}},
        {"binding": 6, "resource": {"buffer": params_buf, "offset": 0, "size": 16}},
    ])

    gates = {}
    f32_report = {}
    for op in OPS:
        pp, fp = pipes[op]
        enc = device.create_command_encoder()
        cp = enc.begin_compute_pass()
        cp.set_pipeline(pp)
        cp.set_bind_group(0, bg)
        cp.dispatch_workgroups(padded // 128)
        cp.set_pipeline(fp)
        cp.set_bind_group(0, bg)
        cp.dispatch_workgroups(padded // 128)
        cp.end()
        device.queue.submit([enc.finish()])
        raw_p = bytes(device.queue.read_buffer(output_buf, 0, pbytes))
        raw_f = bytes(device.queue.read_buffer(output_buf, offFO, fbytes))
        maxrel = Fraction(0)
        bad = 0
        for i in range(n):
            af, bf = pairs[i]
            A = Fraction(*af.as_integer_ratio())
            B = Fraction(*bf.as_integer_ratio())
            if op == "add":
                ref = A + B
            elif op == "sub":
                ref = A - B
            elif op == "mul":
                ref = A * B
            else:
                ref = Fraction(0) if bf == 0.0 else A / B
            words = struct.unpack_from("<IIII", raw_p, i * 16)
            got = unpack_words(words)
            rel = abs(got) if ref == 0 else abs((got - ref) / ref)
            if rel > Fraction(1, 10 ** 30):
                bad += 1
            if rel > maxrel:
                maxrel = rel
        gates[op] = (float(maxrel), bad)
        # f32 reference check vs f64 op on f32-rounded inputs.
        fmax = 0.0
        fvals = struct.unpack_from(f"<{padded}f", raw_f, 0)
        for i in range(n):
            xa, xb = fa_val[i], fb_val[i]
            if op == "div" and xb == 0.0:
                continue
            if not (xa == xa and xb == xb and abs(xa) != float("inf") and abs(xb) != float("inf")):
                continue
            if op == "add":
                r = xa + xb
            elif op == "sub":
                r = xa - xb
            elif op == "mul":
                r = xa * xb
            else:
                r = xa / xb
            g = float(fvals[i])
            if r != 0.0 and r == r and abs(r) != float("inf") and abs(g) != float("inf"):
                fmax = max(fmax, abs((g - r) / r))
        f32_report[op] = fmax

    print("WGSL packed vs exact-Fraction gate (max rel err, bad over 1e-30):")
    for op in OPS:
        print(f"  {op}: max_rel={gates[op][0]:.6e} bad={gates[op][1]}")
    print("WGSL f32 max rel err vs f64 reference on f32 inputs:")
    for op in OPS:
        print(f"  {op}: max_rel={f32_report[op]:.6e}")
    ok = all(g[1] == 0 for g in gates.values())
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
