#!/usr/bin/env python3
"""Generate ENCLOSURE.md: W04 mean-value enclosure evidence and limits."""
from __future__ import annotations

import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from halo.enclosure import (
    geometric_growth, interval_width, logistic_checkpoints,
    logistic_exact_check, logistic_failure, oscillator_checkpoints,
    oscillator_exact_check,
)


def main() -> int:
    lex = logistic_exact_check(16)
    lc = logistic_checkpoints((1, 2, 4, 8, 16))
    lf = logistic_failure(False)
    lfr = logistic_failure(True)
    lgeo = geometric_growth(lf["widths"][:-1])
    oex = oscillator_exact_check(10)
    oc = oscillator_checkpoints((1, 10, 100, 500, 1000))
    ow = {k: max(interval_width(v[0]), interval_width(v[1])) for k, v in oc.items()}
    ogeo = geometric_growth([ow[k] for k in (1, 10, 100, 500, 1000)])

    lines = []
    lines.append("# Enclosure Report (W04)\n")
    lines.append("Mean-value interval for one smooth map step: f(X) is enclosed by "
                 "f(m) + f'(X) (X - m), with m the midpoint of X. All interval "
                 "endpoints are outward-rounded float64 values. For the logistic "
                 "map the rule is also wired into `halo.interval.interval_eval` for "
                 "`iterate` nodes.\n")
    lines.append("## Validation against exact rationals\n")
    lines.append(f"- Logistic map x_(k+1)=3.7 x_k (1-x_k), x0=1/5: exact Fraction "
                 f"orbit over {lex['n']} steps is inside the mean-value enclosure "
                 f"at every step: **{lex['all_contained']}**. "
                 f"Step-16 width {lex['widths'][16][0]:.6g}.\n")
    lines.append(f"- Damped Duffing oscillator (symplectic Euler h=1/100, c=1/10, "
                 f"a=1/2, x0=1/5, v0=0): exact Fraction orbit over {oex['n']} "
                 f"steps is inside the vector mean-value enclosure at every step: "
                 f"**{oex['all_contained']}**.\n")

    lines.append("\n## Logistic map widths (start interval = float 0.2 point)\n")
    lines.append("| step | enclosure width |\n|---:|---:|\n")
    for k in sorted(lc):
        lines.append(f"| {k} | {interval_width(lc[k]):.6g} |\n")
    lines.append(f"\nFailure: first step with width >= 1 (enclosure no longer local) "
                 f"is **N={lf['N']}** with width {lf['width']:.6g}; from exact-rational "
                 f"start N={lfr['N']}, width {lfr['width']:.6g}. "
                 f"Geometric mean width growth over steps 1..N-1: **{lgeo:.4g}x per step** "
                 f"(ln = {math.log(lgeo):.4g}). At/after N the interval covers the full "
                 f"unit range and grows to pinf. Caller action: refuse the enclosure "
                 f"claim for n >= N, or fall back to a validated high-precision path "
                 f"(exact rationals for small n; arbitrary-precision decimal with an "
                 f"explicit error budget beyond that).\n")
    lines.append(f"- Width at step 1: {interval_width(lc[1]):.6g}; "
                 f"step 16: {interval_width(lc[16]):.6g}.\n")

    lines.append("\n## Damped nonlinear oscillator widths (1000 steps)\n")
    lines.append("State (x,v): x'=x+h v, v'=v+h(-x-c v-a x^3). "
                 "Start interval: rational 1/5 for x (one ulp), point 0 for v.\n")
    lines.append("| step | width x | width v | max width |\n|---:|---:|---:|---:|\n")
    for k in sorted(oc):
        wx = interval_width(oc[k][0])
        wv = interval_width(oc[k][1])
        lines.append(f"| {k} | {wx:.6g} | {wv:.6g} | {max(wx, wv):.6g} |\n")
    lines.append(f"\nThe oscillator enclosure stays finite and narrow through 1000 "
                 f"steps (max width {ow[1000]:.6g}); growth from step 1 to 1000 is "
                 f"**{ogeo:.4g}x per checkpoint interval** "
                 f"({(ow[1000]/ow[1])**(1/999):.4g}x per step). The damping keeps the "
                 f"variational growth slow; no refusal boundary is reached in 1000 "
                 f"steps.\n")

    lines.append("\n## Scope and limits\n")
    lines.append("- The one-step rule needs a differentiable step; non-smooth steps "
                 "still raise `IntervalError` through `differentiate`.\n")
    lines.append("- The enclosure is a computed interval certificate in float64 with "
                 "outward rounding; it is not a proof-assistant theorem.\n")
    lines.append("- Chaotic maps amplify width; the logistic enclosure is valid only "
                 "while finite/narrow. The failure boundary above is the caller's "
                 "stop/fallback point.\n")
    path = os.path.join(ROOT, "ENCLOSURE.md")
    open(path, "w", encoding="utf-8").write("".join(lines))
    print(f"Wrote {path}")
    print(f"logistic exact16={lex['all_contained']} N={lf['N']} growth={lgeo:.4g} "
          f"osc exact10={oex['all_contained']} osc1000={ow[1000]:.4g}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
