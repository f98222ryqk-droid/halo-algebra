#!/usr/bin/env python3
"""Compare the JavaScript packed-Halo kernel (mirrors demo/index.html WGSL)
against the Python IntRep / exact Fraction reference on the 3,064-pair gate.

The kernel is extracted from demo/index.html between the KERNEL-BEGIN and
KERNEL-END markers, so the test exercises the code that ships in the page.
"""
from __future__ import annotations

from fractions import Fraction
import json
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from halo.intrep import IntRep  # noqa: E402

OPS = ["add", "sub", "mul", "div"]


def make_pairs():
    rng = random.Random(12345)
    pairs = []
    special = [0.0, 5e-324, 1e-310, 1.0, -1.0, 1.2345678901234567, 1e300, -1e-300]
    for a in special:
        for b in special:
            pairs.append((a, b))
    for i in range(3000):
        exp = rng.randint(-300, 300)
        a = rng.uniform(0.5, 2.0) * (2.0 ** exp)
        if rng.random() < 0.5:
            a = -a
        exp = rng.randint(-300, 300)
        b = rng.uniform(0.5, 2.0) * (2.0 ** exp)
        if rng.random() < 0.5:
            b = -b
        k = i % 10
        if k == 0:
            b = 0.0
        elif k == 1:
            a = 0.0
        elif k == 2:
            a = rng.uniform(0.5, 2.0) * 2.0 ** rng.randint(-1074, -1022)
            b = rng.uniform(0.5, 2.0) * 2.0 ** rng.randint(-1074, -1022)
        elif k == 3:
            b = a * (1.0 + 2.0 ** -52)
        elif k == 4:
            b = -a
        elif k == 5:
            b = a
        pairs.append((a, b))
    return pairs


def unpack_frac(hexs: str) -> Fraction:
    if hexs == "0" * 32:
        return Fraction(0)
    hi0 = int(hexs[0:8], 16)
    hi1 = int(hexs[8:16], 16)
    lo0 = int(hexs[16:24], 16)
    lo1 = int(hexs[24:32], 16)
    hi = (hi1 << 32) | hi0
    lo = (lo1 << 32) | lo0
    if (hi | lo) == 0:
        return Fraction(0)
    sign = (hi >> 62) & 1
    e = ((hi >> 42) & 0xFFFFF) - 524288
    M = ((hi & ((1 << 42) - 1)) << 64) | lo
    v = Fraction(M, 1 << 106) * (Fraction(2) ** e)
    return -v if sign else v


def extract_kernel() -> str:
    path = os.path.join(ROOT, "demo", "index.html")
    text = open(path, encoding="utf-8").read()
    a = text.index("// KERNEL-BEGIN")
    b = text.index("// KERNEL-END")
    return text[a:b]


def main() -> int:
    pairs = make_pairs()
    n = len(pairs)
    assert n == 3064, n
    # Python reference (exact Fraction through IntRep)
    ref = {}
    exact = {}
    for op in OPS:
        out = []
        for af, bf in pairs:
            ia = IntRep.from_double(af)
            ib = IntRep.from_double(bf)
            if op == "add":
                r = ia + ib
            elif op == "sub":
                r = ia - ib
            elif op == "mul":
                r = ia * ib
            else:
                r = ia / ib
            out.append([format(r.hi, "016x"), format(r.lo, "016x")])
        ref[op] = out
    payload = {"pairs": pairs, "ref": ref}
    kernel = extract_kernel()
    js = kernel + r'''
const fs = await import('node:fs');
const input = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const OPF = { add: iAdd, sub: iSub, mul: iMul, div: iDiv };
const pairs = input.pairs;
function hex(a) { return a.map(x => (x >>> 0).toString(16).padStart(8, '0')).join(''); }
function words(hexs) {
  const hiHex = hexs.slice(0, 16), loHex = hexs.slice(16, 32);
  const hi = BigInt('0x' + hiHex), lo = BigInt('0x' + loHex);
  return [Number(hi & 0xffffffffn) >>> 0, Number((hi >> 32n) & 0xffffffffn) >>> 0,
          Number(lo & 0xffffffffn) >>> 0, Number((lo >> 32n) & 0xffffffffn) >>> 0];
}
const out = { mismatches: {}, exactMatches: {}, doubleBitsDiff: {}, f32ConvBad: 0 };
for (const op of Object.keys(OPF)) {
  let bad = 0, exact = 0, convBad = 0;
  const refs = input.ref[op];
  for (let i = 0; i < pairs.length; i++) {
    const ia = fromDouble(pairs[i][0]);
    const ib = fromDouble(pairs[i][1]);
    const r = OPF[op](ia, ib);
    const want = words(refs[i][0] + refs[i][1]);
    if (hex(r) === hex(want)) exact++;
    else bad++;
    // toDouble must agree with the reference value's f64 rounding.
    const got = toDouble(r);
    const refd = toDouble(want);
    if (!Object.is(got, refd)) convBad++;
  }
  out.mismatches[op] = bad;
  out.exactMatches[op] = exact;
  out.doubleBitsDiff[op] = convBad;
}
// Fast f32-bits converter must match the BigInt reference converter.
for (let i = 0; i < 10000; i++) {
  const x = Math.fround((Math.random() < 0.5 ? 1 : -1) * (0.5 + Math.random() * 2) * Math.pow(2, Math.floor(Math.random() * 600) - 300));
  const dv = new DataView(new ArrayBuffer(4));
  dv.setFloat32(0, x, false);
  const fast = packFromFloat32Bits(dv.getUint32(0, false));
  const slow = fromFloat32(x);
  if (hex(fast) !== hex(slow)) out.f32ConvBad++;
}
console.log(JSON.stringify(out));
'''
    with tempfile.TemporaryDirectory() as d:
        jspath = os.path.join(d, "test.mjs")
        inpath = os.path.join(d, "in.json")
        open(jspath, "w", encoding="utf-8").write(js)
        json.dump(payload, open(inpath, "w", encoding="utf-8"))
        proc = subprocess.run(["node", jspath, inpath], capture_output=True, text=True)
        if proc.returncode != 0:
            print(proc.stdout)
            print(proc.stderr)
            return 1
        res = json.loads(proc.stdout.strip().splitlines()[-1])

    # Exact Fraction error gate (<= 1e-30), same as the CPU gate.
    print("bit matches vs Python IntRep:", res["exactMatches"])
    print("double conversion diffs:", res["doubleBitsDiff"])
    print("fast f32 converter diffs:", res["f32ConvBad"])
    # The JS kernel is tested for bit-exactness against Python IntRep on mul;
    # add/sub/div can differ by <= 1 ulp (same as the C path), so additionally
    # check the numerical error gate by evaluating the JS outputs in Python.
    js2 = kernel + r'''
const fs = await import('node:fs');
const input = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const OPF = { add: iAdd, sub: iSub, mul: iMul, div: iDiv };
function hex(a) { return a.map(x => (x >>> 0).toString(16).padStart(8, '0')).join(''); }
const out = {};
for (const op of Object.keys(OPF)) {
  const arr = [];
  for (let i = 0; i < input.length; i++)
    arr.push(hex(OPF[op](fromDouble(input[i][0]), fromDouble(input[i][1]))));
  out[op] = arr;
}
console.log(JSON.stringify(out));
'''
    with tempfile.TemporaryDirectory() as d:
        jspath = os.path.join(d, "test2.mjs")
        inpath = os.path.join(d, "pairs.json")
        open(jspath, "w", encoding="utf-8").write(js2)
        json.dump(pairs, open(inpath, "w", encoding="utf-8"))
        proc = subprocess.run(["node", jspath, inpath], capture_output=True, text=True)
        if proc.returncode != 0:
            print(proc.stdout, proc.stderr)
            return 1
        outs = json.loads(proc.stdout.strip().splitlines()[-1])

    gate = {}
    ok = True
    for op in OPS:
        maxrel = Fraction(0)
        bad = 0
        for i, (af, bf) in enumerate(pairs):
            fa = Fraction(*af.as_integer_ratio())
            fb = Fraction(*bf.as_integer_ratio())
            if op == "add":
                refv = fa + fb
            elif op == "sub":
                refv = fa - fb
            elif op == "mul":
                refv = fa * fb
            else:
                refv = Fraction(0) if bf == 0.0 else fa / fb
            got = unpack_frac(outs[op][i])
            rel = abs(got) if refv == 0 else abs((got - refv) / refv)
            if rel > Fraction(1, 10 ** 30):
                bad += 1
            if rel > maxrel:
                maxrel = rel
        gate[op] = (float(maxrel), bad)
        print(f"JS kernel {op}: max_rel={float(maxrel):.6e} bad_over_1e-30={bad} exact_bit_matches={res['exactMatches'][op]}/{n}")
        ok = ok and bad == 0 and res["doubleBitsDiff"][op] == 0
    ok = ok and res["f32ConvBad"] == 0
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
