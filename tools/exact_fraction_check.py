#!/usr/bin/env python3
"""Re-check emitted 1e8 sample lines with Python fractions.Fraction."""
from __future__ import annotations

import struct
import sys
from fractions import Fraction


def d(bits_hex: str) -> float:
    return struct.unpack(">d", bytes.fromhex(bits_hex))[0]


def main() -> int:
    path = sys.argv[1]
    checked = 0
    bad = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            a = d(parts[0]); b = d(parts[1]); s = d(parts[2]); e = d(parts[3])
            hi = d(parts[4]); lo = d(parts[5]); rexp = int(parts[6])
            fa, fb = Fraction(a), Fraction(b)
            if fa + fb != Fraction(s) + Fraction(e):
                bad += 1
            scale = Fraction(2) ** rexp
            if (Fraction(hi) + Fraction(lo)) * scale != fa + fb:
                bad += 1
            if hi == 0.0:
                if lo != 0.0:
                    bad += 1
            else:
                import math
                p = math.frexp(hi)[1]
                if abs(lo) > math.ldexp(1.0, p - 54):
                    bad += 1
            checked += 1
    print(f"FRACTION_CHECK {checked} {bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
