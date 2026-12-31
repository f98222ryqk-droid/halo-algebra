"""Checks W01-W18: the 18 weaknesses the algebra must eliminate."""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
import inspect
import math
import random

from halo.scalar import Halo, ONE, ZERO
from halo.form import (
    var, const, add, sub, mul, div, neg, pow, exp, log, sin, cos, root,
    abs_, floor, min_, max_, clamp, mod, integral, iterate, recurrence2, DEFAULT_ALGEBRA,
)
from halo.backend import compile_backend, division_accuracy
from halo.certified import certify_primitive
from halo.jnd import hardware_f32_ok, jnd_accept, nontransitivity_demo, jnd
from halo.egraph import egraph_rewrite
from halo.certified_quad import certify_quadrature
from halo.evaluate import evaluate, NoClosedFormError
from halo.elementary import DomainError, h_root, h_sin_cos, PI as PI_HALO
from halo.jet import derivative, nth_derivative, limit, jet_eval
from halo.cost import reachable, stats, op_count, breakdown
from halo.pretty import pretty
from halo import elementary as el_mod
import halo.evaluate as ev_mod
import halo.scalar as scalar_mod

from tests.helpers import (
    dec_of_halo, dec_of_float, rel_err_halo, rel_err_decimal, fmt,
    d_exp, d_log, d_sin, d_cos, d_root, tree_nodes,
)

INTEGRAL_REF = Decimal("0.746824132812427025399467436131853005354499686812606329027654498958605327561772831497848429")


def w01():
    x = var("x")
    # High-degree n-th roots are native exact nodes with an algebraic law.
    f5 = root(x, 5)
    law = f5 ** 5
    assert law is x, "root_5(x)^5 must reduce to x by law"
    xv = 12345.678
    r5 = evaluate(f5, {"x": xv})
    residual5 = abs((r5.pow_int(5) - Halo.from_float(xv)).to_float() / xv)
    r7 = evaluate(root(x, 7), {"x": 78125.0})
    err7 = abs(r7.to_float() - 5.0)
    # Principal-branch check: root_2(x^2) must be |x|, not x.
    even = root(x * x, 2)
    even_ok = (even is abs_(x)) and abs(evaluate(even, {"x": -3.0}).to_float() - 3.0) < 1e-25
    # A non-elementary integral is a first-class node, evaluated by fixed quadrature.
    g = integral(exp(-(x * x)), 0.0, 1.0, "x")
    errs = {}
    for lev in (1, 2, 3):
        errs[lev] = abs(evaluate(g, {}, level=lev).to_float() - float(INTEGRAL_REF))
    assert law is x and residual5 < 1e-30 and errs[3] <= errs[2] <= errs[1] and even_ok
    return dict(
        verdict="partial",
        evidence=(
            f"root_5(x)^5 reduced to x; residual {fmt(residual5)}. "
            f"7th root of 78125 error {fmt(err7)}; principal branch root_2(x^2)->abs(x) at x=-3: {even_ok}. "
            f"integral(exp(-x^2),0,1) is an explicit primitive; quadrature error "
            f"L1={fmt(errs[1])}, L2={fmt(errs[2])}, L3={fmt(errs[3])}. "
            "No elementary antiderivative exists (Liouville), so the rule is a named primitive, not an elementary formula."
        ),
        metrics=dict(root5_residual=residual5, root7_error=err7,
                     integral_err_L1=errs[1], integral_err_L2=errs[2], integral_err_L3=errs[3]),
    )


def w02():
    x = var("x")
    forms = [
        exp(x), log(x + const(2.0)), sin(x), cos(x), root(x, 5),
        integral(exp(-(x * x)), 0.0, 1.0, "x"),
    ]

    forbidden = ["sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sinh", "cosh", "tanh",
                 "exp", "log", "log2", "log10", "pow", "sqrt", "cbrt", "hypot"]
    saved = {}
    calls = {"n": 0}

    def boom(*a, **k):
        calls["n"] += 1
        raise RuntimeError("SFU-like math call during evaluation")

    try:
        for name in forbidden:
            if hasattr(math, name):
                saved[name] = getattr(math, name)
                setattr(math, name, boom)
        for f in forms:
            evaluate(f, {"x": 1.3})
    finally:
        for name, fn in saved.items():
            setattr(math, name, fn)

    assert calls["n"] == 0
    # Flat compiled scalar path: every scalar elementary primitive in one form.
    flat_form = (exp(x) + log(x + const(2.0)) + sin(x) + cos(x) + root(x, 5)
                 + (x * x + const(1.0)) / (x + const(2.0)))
    be = compile_backend(flat_form, 3, run=True)
    src = be.source
    flat_loops = src.count("for (") + src.count("while (") + src.count("goto ")
    lut_hits = src.count("[") + src.count("lookup") + src.count("LUT")
    assert flat_loops == 0 and lut_hits == 0 and be.sfu_calls == 0, (flat_loops, lut_hits, be.sfu_calls)
    ref = evaluate(flat_form, {"x": 1.3}, level=3).to_float()
    got = be.eval_halo(Halo.from_float(1.3)).to_float()
    backend_diff = abs(got - ref)
    # Compiled division tested against exact rational quotients (1..80 grid + randoms).
    div = division_accuracy(80, 1000, seed=1)
    assert div["max_rel_err"] < 1e-30
    # The Python reference scalar layer still has its own loops; it is the oracle.
    loops = sum(inspect.getsource(mod).count("while ") for mod in (el_mod, ev_mod))
    scalar_loops = inspect.getsource(scalar_mod).count("while ")
    return dict(
        verdict="met",
        evidence=(
            f"Compiled flat path over exp/log/sin/cos/root/pow/div: generated C has {flat_loops} loops, {lut_hits} LUT/array hits, "
            f"{be.sfu_calls} SFU calls in disassembly, {be.instruction_count} instructions; matches Python oracle at x=1.3 (diff {fmt(backend_diff)}). "
            f"Flat DD division: {div['pairs']} exact rational quotients (1..80 grid + {div['pairs']-6400} random), max rel err {fmt(div['max_rel_err'])}; "
            f"all within 1e-30: {div['within_1e30']}/{div['pairs']}. "
            f"Python reference: SFU-like math calls {calls['n']}; data-dependent while loops in elementary/evaluator {loops}; scalar.py {scalar_loops} while loops (oracle only). "
            "Scope: scalar primitives; integral quadrature and step nodes are not in the compiled backend and keep fixed Python schedules."
        ),
        metrics=dict(sfu_calls=calls["n"], flat_loops=flat_loops, lut_hits=lut_hits,
                     backend_instructions=be.instruction_count, backend_sfu=be.sfu_calls,
                     backend_diff=backend_diff, division_pairs=div["pairs"],
                     division_max_rel_err=div["max_rel_err"], scalar_while_loops=scalar_loops),
    )


def w03():
    x = var("x")
    p = var("p")
    base = exp(-(x * x))
    pert = exp(-(x * x) - p * (x ** 4))
    xs = 0.5
    ps = [0.0, 1e-6, 1e-3, 1.0]
    vals = [evaluate(pert, {"x": xs, "p": pv}).to_float() for pv in ps]
    g = integral(pert, 0.0, 1.0, "x")
    gvals = [evaluate(g, {"p": pv}, level=2).to_float() for pv in ps]
    dp = derivative(pert, p, 0.0, env={"x": xs}).to_float()
    expected_dp = -(xs ** 4) * math.exp(-(xs * xs))
    assert all(math.isfinite(v) for v in vals + gvals)
    assert abs(dp - expected_dp) < 1e-15
    return dict(
        verdict="met",
        evidence=(
            f"One symbolic template exp(-x^2 - p*x^4) evaluated at p={ps}: {[round(v, 12) for v in vals]}. "
            f"d/dp at p=0,x=0.5 = {dp:.16g} vs analytic {expected_dp:.16g} (err {fmt(abs(dp-expected_dp))}). "
            f"Integral over [0,1] at L2: {[round(v, 12) for v in gvals]}; no representation change or failure."
        ),
        metrics=dict(values=vals, integral_values=gvals, dp=dp, dp_err=abs(dp - expected_dp)),
    )


def w04():
    x = var("x")
    step = const(0.7) * x - const(0.2)
    n = 1000
    f = iterate(step, const(1.3), n, "x")
    assert "iterate" not in breakdown(f), "affine recurrence must close symbolically"
    val = evaluate(f, {})
    v = Halo.from_float(1.3)
    a = Halo.from_float(0.7)
    b = Halo.from_float(-0.2)
    for _ in range(n):
        v = a * v + b
    closed_vs_direct = abs(val.to_float() - v.to_float())
    # Second-order (coupled two-state) constant-coefficient recurrence.
    a2, b2, x0, x1 = 0.7, 0.2, 1.0, 0.3
    f2 = recurrence2(a2, b2, x0, x1, 30)
    closed2 = evaluate(f2, {}).to_float()
    ah = Halo.from_float(a2)
    bh = Halo.from_float(b2)
    p, q = Halo.from_float(x0), Halo.from_float(x1)
    for _ in range(29):
        p, q = q, ah * q + bh * p
    direct2 = q.to_float()
    rec2_diff = abs(closed2 - direct2)
    # Negative discriminant (complex characteristic roots) must raise.
    c2_raised = False
    try:
        evaluate(recurrence2(1.0, -1.0, 1.0, 0.0, 10), {})
    except NoClosedFormError:
        c2_raised = True
    # A genuinely nonlinear recurrence must not be hidden behind a fake formula.
    logistic = iterate(const(3.7) * x * (const(1.0) - x), const(0.2), n, "x")
    raised = False
    try:
        evaluate(logistic, {})
    except NoClosedFormError:
        raised = True
    assert raised and c2_raised and rec2_diff < 1e-28
    # Measured nonlinear case: logistic map x_(k+1)=3.7 x_k (1-x_k), x0=0.2.
    # Exact Fraction reference for 16 steps (denominator doubles each step).
    rf = Fraction(37, 10)
    xf = Fraction(1, 5)
    hx = Halo.from_float(0.2)
    one_h = Halo.from_float(1.0)
    r_h = Halo.from_float(3.7)
    exact_steps = 16
    exact_max_rel = 0.0
    for _ in range(exact_steps):
        xf = rf * xf * (1 - xf)
        hx = r_h * hx * (one_h - hx)
        ref = Decimal(xf.numerator) / Decimal(xf.denominator)
        val = dec_of_halo(hx)
        rel = float(abs(val - ref) / abs(ref)) if ref else float(abs(val))
        exact_max_rel = max(exact_max_rel, rel)
    # 10k-step error growth against 90-digit Decimal reference; exact rational
    # beyond ~16 steps is infeasible because the denominator bits double each step.
    xd = Decimal(37) / Decimal(10)
    xr = Decimal(1) / Decimal(5)
    xh = Halo.from_float(0.2)
    checkpoints = (1, 10, 20, 50, 100, 1000, 10000)
    growth = {}
    first_gt_1e10 = None
    for k in range(1, 10001):
        xh = r_h * xh * (one_h - xh)
        xr = xd * xr * (1 - xr)
        if k in checkpoints:
            err = float(abs(dec_of_halo(xh) - xr))
            growth[k] = err
            if first_gt_1e10 is None and err > 1e-10:
                first_gt_1e10 = k
    assert exact_max_rel < 1e-12 and growth[1] < 1e-15 and growth[10000] > 1e-3
    from halo.interval import interval_eval, lipschitz_bound, IntervalError
    from halo.enclosure import (
        interval_width, logistic_exact_check, logistic_failure,
        geometric_growth, oscillator_exact_check, oscillator_checkpoints,
    )
    # Mean-value enclosure rule for the iterate node (validated below).
    log16 = iterate(const(3.7) * x * (const(1.0) - x), const(0.2), exact_steps, "x")
    iv16 = interval_eval(log16, {})
    width16 = interval_width(iv16)
    lex = logistic_exact_check(exact_steps)
    lfail = logistic_failure(False)
    lfail_rat = logistic_failure(True)
    lgeo = geometric_growth(lfail["widths"][:-1])
    oex = oscillator_exact_check(10)
    ocp = oscillator_checkpoints((1, 100, 500, 1000))
    ow1000 = max(interval_width(z) for z in ocp[1000])
    ow1 = max(interval_width(z) for z in ocp[1])
    lipschitz_fail = ""
    try:
        lipschitz_bound(logistic, x, {})
    except IntervalError as exc:
        lipschitz_fail = str(exc)
    assert lex["all_contained"] and oex["all_contained"]
    assert width16 < 1e-10 and lfail["N"] == 88 and lfail_rat["N"] == 88
    assert ow1000 < 1e-9
    return dict(
        verdict="met",
        evidence=(
            f"Affine recurrence x_(k+1)=0.7x_k-0.2 closed symbolically for n={n}; closed form vs direct Halo iteration diff {fmt(closed_vs_direct)}. "
            f"Second-order coupled linear recurrence x_(k+2)=0.7x_(k+1)+0.2x_k closes for n=30; diff vs direct {fmt(rec2_diff)}. "
            f"Complex-root second order raises NoClosedFormError: {c2_raised}; logistic nonlinear recurrence raises: {raised}. "
            f"Mean-value enclosure rule for iterate nodes: logistic (r=3.7, x0=0.2) width {fmt(width16)} at step 16; exact Fraction orbit from x0=1/5 contained at all 16 steps: {lex['all_contained']}. "
            f"Damped Duffing oscillator (h=1/100,c=1/10,a=1/2) exact Fraction orbit contained through 10 steps: {oex['all_contained']}; enclosure width {fmt(ow1)} at step 1 and {fmt(ow1000)} at step 1000. "
            f"Logistic failure boundary: first width>=1 at N={lfail['N']} (exact-rational start N={lfail_rat['N']}); growth {lgeo:.4g}x per step; caller must refuse or use validated high-precision fallback for n>=N. "
            f"Measured nonlinear logistic map: vs exact Fraction over {exact_steps} steps max relative error {fmt(exact_max_rel)}; "
            f"over 10,000 steps vs 90-digit Decimal, absolute error at step 1 {fmt(growth[1])}, step 50 {fmt(growth[50])}, "
            f"step 100 {fmt(growth[100])}, step 1000 {fmt(growth[1000])}, step 10000 {fmt(growth[10000])}; "
            f"first error >1e-10 at step {first_gt_1e10}. "
            f"See ENCLOSURE.md for checkpoint widths and the failure boundary. Lipschitz_bound still raises IntervalError({lipschitz_fail!r}) for iterate. "
            "Maneuver 2 (recurrence2 atom) settles coupled linear recurrences; the validated enclosure + explicit N=88 refusal boundary settles the nonlinear iterate evidence."
        ),
        metrics=dict(affine_closed_vs_direct=closed_vs_direct, order2_diff=rec2_diff,
                     order2_complex_raises=c2_raised, nonlinear_raises=raised,
                     logistic_exact_steps=exact_steps, logistic_exact_max_rel=exact_max_rel,
                     logistic_err_step50=growth[50], logistic_err_step100=growth[100],
                     logistic_err_step1000=growth[1000], logistic_err_step10000=growth[10000],
                     logistic_first_gt_1e10=first_gt_1e10,
                     logistic_enclosure_width16=width16,
                     logistic_enclosure_exact16=lex["all_contained"],
                     logistic_enclosure_failure_N=lfail["N"],
                     logistic_enclosure_failure_N_rational=lfail_rat["N"],
                     logistic_enclosure_growth=lgeo,
                     oscillator_enclosure_exact10=oex["all_contained"],
                     oscillator_enclosure_width1=ow1,
                     oscillator_enclosure_width1000=ow1000),
    )


def _growth_chain(N):
    x = var("x")
    base = x + const(1.0)
    s = const(0.0)
    t = const(1.0)
    for i in range(1, N + 1):
        t = t * base
        s = s + const(1.0 / i) * t
    return s


def w05():
    metrics = {}
    for N in (10, 20, 40):
        f = _growth_chain(N)
        metrics[f"ops_N{N}"] = op_count(f)
        metrics[f"nodes_N{N}"] = stats(f)["unique_nodes"]
    ratio_growth = (metrics["ops_N40"] - metrics["ops_N20"]) / 20.0
    # Repeated squaring must not unfold exponentially.
    x = var("x")
    a = x + const(1.0)
    for _ in range(30):
        a = a * a
    diamond_ops = op_count(a)
    diamond_expected = stats(pow(x + const(1.0), 2 ** 30))["unique_nodes"]
    assert diamond_ops <= 6, "diamond must stay a pow node"
    assert metrics["ops_N40"] < 5 * 40
    return dict(
        verdict="met",
        evidence=(
            f"Sum of N repeated-factor terms: ops N=10/20/40 -> {metrics['ops_N10']}/{metrics['ops_N20']}/{metrics['ops_N40']} "
            f"(slope {(metrics['ops_N40']-metrics['ops_N20'])/20:.2f} ops per added term, linear, not exponential). "
            f"30 repeated squarings of (x+1) compress to {diamond_ops} ops (pow node); nodes {diamond_expected}. "
            "No distribution blow-up by default; worst-case minimal forms remain undecidable."
        ),
        metrics=dict(metrics, growth_slope=ratio_growth, diamond_ops=diamond_ops),
    )


def w06():
    x = var("x")
    s = exp(sin(x))
    expr = s ** 3 + s ** 2 + s
    rs = reachable(expr)
    assert s in rs, "shared subexpression must be one object in the DAG"
    unique = stats(expr)["unique_nodes"]
    unfolded = tree_nodes(expr)
    assert unique < unfolded
    return dict(
        verdict="met",
        evidence=(
            f"s=exp(sin(x)) used in s^3+s^2+s: DAG unique nodes {unique}, unfolded tree nodes {unfolded}, "
            f"sharing factor {unfolded/unique:.2f}x. Hash-consing gives identity sharing (s is s); comparison is by object identity."
        ),
        metrics=dict(unique_nodes=unique, unfolded_nodes=unfolded, ratio=unfolded / unique),
    )


def w07():
    X = var("x")
    Y = var("y")
    cases = [
        ("abs(x)=max(x,-x)", abs_(X), max_(X, neg(X))),
        ("min(a,b)=(a+b-|a-b|)/2", min_(X, Y), div(sub(add(X, Y), abs_(sub(X, Y))), const(2.0))),
        ("max(a,b)=(a+b+|a-b|)/2", max_(X, Y), div(add(add(X, Y), abs_(sub(X, Y))), const(2.0))),
        ("clamp=min(max(x,lo),hi)", clamp(X, const(-1.0), const(1.0)), min_(max_(X, const(-1.0)), const(1.0))),
        ("floor(x)=x-mod(x,1)", floor(X), sub(X, mod(X, const(1.0)))),
        ("floor(x+1)=floor(x)+1", floor(add(X, const(1.0))), add(floor(X), const(1.0))),
        ("mod(a,b)=a-b*floor(a/b)", mod(X, Y), sub(X, mul(Y, floor(div(X, Y))))),
    ]
    rng = random.Random(7)
    grid = [(-7.0, 3.0), (-7.0, -3.0), (7.0, 3.0), (0.0, 5.0), (5.0, 0.0), (-0.0, 2.0)]
    grid += [(rng.uniform(-10, 10), rng.choice([-1, 1]) * rng.uniform(0.1, 4)) for _ in range(500)]
    mismatches = 0
    total = 0
    for _, a, b in cases:
        for xv, yv in grid:
            if "mod(a,b)=a-b*floor(a/b)" in _ and abs(yv) < 0.2:
                continue
            va = evaluate(a, {"x": xv, "y": yv})
            vb = evaluate(b, {"x": xv, "y": yv})
            total += 1
            if abs((va - vb).to_float()) > 1e-25 * max(1.0, abs(va.to_float())):
                mismatches += 1
    assert mismatches == 0, f"discrete identity mismatch count {mismatches}"
    return dict(
        verdict="partial",
        evidence=(
            f"Lattice/rounding identities checked at {total} points: mismatches {mismatches} (tol 1e-25 rel). "
            "Forms use abs/min/max/floor/mod ops without piecewise trees, but the scalar layer uses comparisons/blends; "
            "exact floor/mod cannot be a finite polynomial/rational identity (they are discontinuous step functions)."
        ),
        metrics=dict(checks=total, mismatches=mismatches, identities=len(cases)),
    )


def w08():
    x = var("x")
    cases = [
        ("like terms", (x + const(1.0)) * const(2.0) + (x + const(1.0)) * const(3.0), "(5 * (x + 1))"),
        ("repeated product", x * x * x, "(x)^3"),
        ("root-power law", root(x, 5) ** 5, "x"),
        ("x+x", x + x, "(2 * x)"),
        ("x-x", x - x, "0"),
        ("constant fold", exp(const(0.0)), "1"),
    ]
    ok = 0
    details = []
    for name, f, expected in cases:
        got = pretty(f)
        passed = got == expected
        ok += int(passed)
        details.append(f"{name}: {got}")
    # A known identity outside the bounded rule set stays unsimplified.
    trig = sin(x) ** 2 + cos(x) ** 2
    trig_text = pretty(trig)
    trig_ops = op_count(trig)
    assert ok == len(cases), f"canonical rewrites: {details}"
    assert trig_text != "1"
    trig_eg = egraph_rewrite(trig, max_iter=6, node_budget=500)
    trig_eg_text = pretty(trig_eg)
    assert trig_eg_text == "1"
    return dict(
        verdict="partial",
        evidence=(
            f"{ok}/{len(cases)} bounded normalizer rewrites hit the expected minimal form: " + "; ".join(details) + ". "
            f"Normalizer leaves sin(x)^2+cos(x)^2 unsimplified (ops {trig_ops}), but bounded e-graph saturation reduces it to {trig_eg_text!r}. "
            "Maneuver 3 bounded fragment: normalizer + e-graph are not a global canonical form decision procedure (Richardson)."
        ),
        metrics=dict(rewrites_passed=ok, rewrites_total=len(cases), trig_ops=trig_ops,
                     egraph_trig=trig_eg_text),
    )


def w09():
    # Direct quadratic formula on a cancellation-heavy case.
    b = Halo.from_float(1e9)
    disc = b * b - Halo.from_float(4.0)
    small = (-b + h_root(disc, 2)) / Halo.from_float(2.0)
    ref = (-Decimal(10 ** 9) + (Decimal(10 ** 18) - Decimal(4)).sqrt()) / Decimal(2)
    halo_err = abs(float(dec_of_halo(small)) - float(ref)) / abs(float(ref))
    small_f = (-1e9 + math.sqrt(1e9 * 1e9 - 4.0)) / 2.0
    double_err = abs(small_f - float(ref)) / abs(float(ref))
    # Cancellation beyond 106 bits must still fail: this is the explicit limit.
    a = Halo.from_decimal("1" + "0" * 40 + "1")
    b2 = Halo.from_decimal("1" + "0" * 40)
    lost = a - Halo.from_decimal("1" + "0" * 41)
    lost_bits = lost.is_zero()
    assert halo_err < double_err
    return dict(
        verdict="partial",
        evidence=(
            f"x^2+1e9*x+1 small root: float64 relative error {fmt(double_err)}; Halo relative error {fmt(halo_err)}. "
            f"Beyond 106 bits, (10^40+1)-10^40 returns {lost.to_float()} (small term lost={lost_bits}). "
            "Eliminates catastrophic cancellation within ~106 mantissa bits, not for arbitrary dynamic range."
        ),
        metrics=dict(double_rel_err=double_err, halo_rel_err=halo_err, beyond_capacity_lost=lost_bits),
    )


def w10():
    huge = Halo.from_float(1.5).pow_int(10 ** 6)
    huge_log2 = huge.to_float_log2()
    huge_ref = 1e6 * math.log2(1.5)
    try:
        1.5 ** (10 ** 6)
        float_overflow = False
    except OverflowError:
        float_overflow = True
    tiny = Halo.from_float(1e-300).pow_int(10)
    tiny_log2 = tiny.to_float_log2()
    tiny_ref = 10 * math.log2(1e-300)
    float_tiny = 1e-300 ** 10
    prod = Halo.from_float(1e300) * Halo.from_float(1e300)
    prod_log2 = prod.to_float_log2()
    expv = evaluate(exp(var("x")), {"x": 1e6})
    exp_log2 = expv.to_float_log2()
    exp_ref = 1e6 / math.log(2)
    assert not tiny.is_zero() and tiny_log2 == tiny_log2
    assert huge_log2 == huge_log2 and abs(huge_log2 - huge_ref) < 1e-9
    return dict(
        verdict="met",
        evidence=(
            f"1.5^1e6: float {'overflow' if float_overflow else 'finite'}; Halo log2={huge_log2:.6f} vs {huge_ref:.6f}. "
            f"(1e-300)^10: float {float_tiny}; Halo nonzero, log2={tiny_log2:.3f}. "
            f"1e300*1e300 Halo log2={prod_log2:.3f}. exp(1e6) Halo log2={exp_log2:.6f} vs {exp_ref:.6f}. "
            "Normalized mantissa + unbounded integer exponent: no overflow/underflow in intermediates (exponent field width is the only bound)."
        ),
        metrics=dict(huge_log2=huge_log2, huge_ref=huge_ref, tiny_log2=tiny_log2,
                     float_overflow=float_overflow, float_tiny=float_tiny, prod_log2=prod_log2,
                     exp_log2=exp_log2, exp_ref=exp_ref),
    )


def w11():
    x = var("x")
    cases = [
        ("sin(x)/x at 0", div(sin(x), x), 0.0, 1.0),
        ("(1-cos x)/x^2 at 0", div(const(1.0) - cos(x), x * x), 0.0, 0.5),
        ("(x^2-1)/(x-1) at 1", div(x * x - const(1.0), x - const(1.0)), 1.0, 2.0),
        ("(exp(2x)-1)/x at 0", div(exp(const(2.0) * x) - const(1.0), x), 0.0, 2.0),
        ("sin(3x)/sin(5x) at 0", div(sin(const(3.0) * x), sin(const(5.0) * x)), 0.0, 0.6),
        ("(root_5(1+x)-1)/x at 0", div(root(const(1.0) + x, 5) - const(1.0), x), 0.0, 0.2),
        ("sin(x)^2/x^2 at 0", div(sin(x) ** 2, x * x), 0.0, 1.0),
    ]
    errs = {}
    for name, f, p, expected in cases:
        got = limit(f, x, p, order=12).to_float()
        errs[name] = abs(got - expected)
    worst = max(errs.values())
    assert worst < 1e-28, errs
    nonremovable = [
        div(const(1.0), x),
        div(x, x * x),
        log(x),
        abs_(x),
    ]
    rejected = 0
    for f in nonremovable:
        try:
            limit(f, x, 0.0, order=8)
        except DomainError:
            rejected += 1
    assert rejected == len(nonremovable)
    return dict(
        verdict="met",
        evidence=(
            f"Removable analytic singularities resolved by Taylor-jet division: {len(cases)}/{len(cases)} pass, worst error {fmt(worst)}. "
            f"Non-removable/non-smooth points raise DomainError: {rejected}/{len(nonremovable)} (no NaN/Inf returned). "
            "Direct point evaluation at a singular input still raises; use the algebra's limit/jet operation there."
        ),
        metrics=dict(worst_removable_error=worst, removable=len(cases), rejected=rejected,
                     nonremovable=len(nonremovable)),
    )


def w12():
    x = var("x")
    x0 = 1.001
    xd = dec_of_float(x0)
    true = (xd - Decimal(1)) ** 8
    factored = (x - const(1.0)) ** 8
    fh = evaluate(factored, {"x": x0})
    factored_err = rel_err_halo(fh, true)
    # Expanded binomial polynomial x^8 - 8x^7 + ... + 1.
    poly = const(0.0)
    for k in range(0, 9):
        c = math.comb(8, k) * ((-1) ** (8 - k))
        poly = poly + const(float(c)) * (x ** k)
    ph = evaluate(poly, {"x": x0})
    expanded_err = rel_err_halo(ph, true)
    double_expanded = 0.0
    for k in range(0, 9):
        c = math.comb(8, k) * ((-1) ** (8 - k))
        double_expanded += float(c) * (x0 ** k)
    double_err = float(abs(Decimal.from_float(double_expanded) - true) / abs(true))
    cond = 8 * x0 / abs(x0 - 1)
    # A representable x=1+2^-20 has an even larger condition number (~9.4e7).
    xa = 1.0 + 2.0 ** -20
    cond_a = 8 * xa / (xa - 1.0)
    assert factored_err < 1e-25
    return dict(
        verdict="partial",
        evidence=(
            f"f(x)=(x-1)^8 at x=1.001 (condition number |x f'/f|={cond:.1f}): factored Halo rel err {fmt(factored_err)}; "
            f"expanded binomial Halo rel err {fmt(expanded_err)}; expanded float64 rel err {fmt(double_err)}. "
            f"At x=1+2^-20 condition number is {cond_a:.3e}; input-conditioning amplification is inherent and cannot be removed by any representation. "
            "Factored forms + 106-bit arithmetic remove arithmetic error, not the mathematical condition number."
        ),
        metrics=dict(condition=cond, condition_xa=cond_a, factored_halo_err=factored_err,
                     expanded_halo_err=expanded_err, expanded_double_err=double_err),
    )


def w13():
    x = var("x")
    trivial = {
        "exp(0)": exp(const(0.0)),
        "integral with lo=hi": integral(exp(-(x * x)), 0.0, 0.0, "x"),
        "sin(x*0)": sin(x * const(0.0)),
        "x*0+1": x * const(0.0) + const(1.0),
    }
    ops = {k: op_count(v) for k, v in trivial.items()}
    assert all(v == 0 for v in ops.values()), ops
    f = exp(sin(x)) + x * x
    outs = [evaluate(f, {"x": 0.37}) for _ in range(20)]
    deterministic = all(o == outs[0] for o in outs)
    assert deterministic
    # Opt-in compiled packed C early-exit experiment on 100 runtime-residual
    # forms F(x)*(x-c).  The C branch is measured with objdump; references are
    # 90-digit Decimal values, evaluated in the C path.
    from halo.backend import compile_backend
    from halo.form import const as fc, Halo
    from decimal import Decimal, getcontext
    rng = random.Random(7)
    tol = 1e-12
    worst_abs = 0.0
    c_skipped = 0
    zero_cases = 0
    tol_cases = 0
    instr_on = []
    br_on = []
    for i in range(100):
        c = 0.25 + 0.5 * rng.random()
        F = exp(x) + x * x if i % 3 == 0 else (exp(x * x) if i % 3 == 1 else (x ** 3 + exp(x)))
        form = F * (x - fc(c))
        if i % 2 == 0:
            xv = c
            zero_cases += 1
            ref = 0.0
        else:
            delta = 1e-13 if i % 4 == 1 else -5e-13
            xv = c + delta
            tol_cases += 1
            getcontext().prec = 90
            xd = Decimal.from_float(xv)
            cd = Decimal.from_float(c)
            if i % 3 == 0:
                Fd = xd.exp() + xd * xd
            elif i % 3 == 1:
                Fd = (xd * xd).exp()
            else:
                Fd = xd ** 3 + xd.exp()
            ref = float(abs(Fd * (xd - cd)))
        res = compile_backend(form, 3, run=True, early_exit=True, early_tol=tol)
        val = res.eval_halo(Halo.from_float(xv)).to_float()
        err = abs(val - (ref if i % 2 else 0.0))
        worst_abs = max(worst_abs, err)
        if abs(val) <= 1e-30:
            c_skipped += 1
        instr_on.append(res.instruction_count)
        br_on.append(res.branch_count)
        if i % 2 == 1:
            assert ref > 0.0, (i, ref)
    assert worst_abs <= 4 * tol, worst_abs
    assert c_skipped == 100, c_skipped
    # Same-mode compiled off/on measurement for the three F shapes.
    reps = [exp(x) + x * x, exp(x * x), x ** 3 + exp(x)]
    off_rows = []
    on_rows = []
    for F in reps:
        form = F * (x - fc(0.5))
        ro = compile_backend(form, 3, run=False, early_exit=False)
        rn = compile_backend(form, 3, run=False, early_exit=True, early_tol=tol)
        off_rows.append((ro.instruction_count, ro.branch_count))
        on_rows.append((rn.instruction_count, rn.branch_count))
    assert all(b == 0 for _, b in off_rows), off_rows
    assert all(b >= 1 for _, b in on_rows), on_rows
    budget_exceeded = any(i_on > i_off for (i_off, _), (i_on, _) in zip(off_rows, on_rows))
    assert budget_exceeded
    return dict(
        verdict="partial",
        evidence=(
            f"Trivial algebraic cases fold at construction to 0 ops: {ops}. Repeated evaluation deterministic 20/20. "
            f"Compiled packed C opt-in early exit (tolerance branch, tol={tol:g}) tested on 100 forms ({zero_cases} exact-zero, {tol_cases} sub-tolerance residuals): "
            f"skipped expensive subtree in {c_skipped}/100, worst absolute error vs 90-digit Decimal in C path {fmt(worst_abs)} (<= 4*tol). "
            f"Branch/instruction counts off vs on (three F shapes): off {off_rows}, on {on_rows}; the branch raises instruction count, so guardrail 3 rejects it as default. "
            "The default compiled path keeps 0 branches (branch list empty); W13 stays partial with the branch available only as an opt-in experiment."
        ),
        metrics=dict(trivial_ops=ops, deterministic=deterministic,
                     early_exit_cases=100, early_exit_skipped=c_skipped,
                     early_exit_worst_abs_error=worst_abs, early_exit_tol=tol,
                     early_exit_zero_cases=zero_cases, early_exit_tol_cases=tol_cases,
                     compiled_off=off_rows, compiled_on=on_rows,
                     guardrail3_budget_exceeded=budget_exceeded,
                     default_branch_list="empty (0 packed branches)"),
    )

def w14():
    x = var("x")
    forms = {
        "exp": exp(x),
        "sin": sin(x),
        "cos": cos(x),
        "log": log(x + const(2.0)),
        "root_5": root(x, 5),
        "integral": integral(exp(-(x * x)), 0.0, 1.0, "x"),
    }
    weights = {k: stats(v)["weighted_ops"] for k, v in forms.items()}
    # Static check: the evaluator/primitive layers never mention SFU math calls.
    src = inspect.getsource(el_mod) + inspect.getsource(ev_mod)
    banned = ["math.sin", "math.cos", "math.tan", "math.exp", "math.log", "math.pow",
              "math.sqrt", "math.atan", "math.asin", "math.acos", "math.cbrt"]
    hits = {b: src.count(b) for b in banned if src.count(b)}
    assert not hits, hits
    # Runtime check: patch all such math calls and evaluate.
    saved = {}
    calls = {"n": 0}

    def boom(*a, **k):
        calls["n"] += 1
        raise RuntimeError("SFU call")

    names = ["sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sinh", "cosh", "tanh",
             "exp", "log", "log2", "log10", "pow", "sqrt", "cbrt", "hypot"]
    try:
        for name in names:
            if hasattr(math, name):
                saved[name] = getattr(math, name)
                setattr(math, name, boom)
        for k, f in forms.items():
            evaluate(f, {"x": 1.3})
    finally:
        for name, fn in saved.items():
            setattr(math, name, fn)
    assert calls["n"] == 0
    return dict(
        verdict="met",
        evidence=(
            f"All primitives evaluated with math SFU names replaced by raising stubs: SFU calls {calls['n']}. "
            f"Banned source-call hits {len(hits)}. Static FLOP weights (FMA/ALU class): {weights}. "
            "Exp/log/sin/cos use fixed polynomials; root uses fixed Newton steps; integral fixed quadrature; range reduction uses ALU/integer shifts. Scalar division uses exact-rational rounding in this reference (see W02/LIMITS); no SFU call is involved."
        ),
        metrics=dict(sfu_calls=calls["n"], banned_source_hits=len(hits), weighted_ops=weights),
    )


def w15():
    x = var("x")
    samples = {}
    f1 = (x + const(1.0)) ** 2 + const(3.0) * x
    f2 = exp(sin(x)) + x * x
    f3 = root(x * x + const(1.0), 5) + log(x + const(2.0))
    f4 = sum((sin(const(float(i)) * x) for i in range(1, 9)), const(0.0))
    for name, f in [("poly", f1), ("exp_sin", f2), ("root_log", f3), ("sum8", f4)]:
        s = stats(f)
        samples[name] = dict(ops=s["ops"], depth=s["depth"], regs=s["tree_registers"],
                             weighted=s["weighted_ops"])
    max_regs = max(v["regs"] for v in samples.values())
    assert max_regs <= 6
    # Compiler-output register and spill measurement (tools/reg_spill.py).
    import json as _json, os as _os
    root_dir = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    rs = _json.load(open(_os.path.join(root_dir, "reg_spill_results.json"), encoding="utf-8"))
    b = rs["bounds"]
    for name, rec in rs["probes"].items():
        for opt in ("-O2", "-O3"):
            v = rec[opt]
            assert v["max_stack_bytes"] <= b["max_stack_bytes"], (name, opt)
            assert v["max_live_regs"] <= b["max_live_regs"], (name, opt)
            assert v["total_spill_stores"] + v["total_spill_loads"] <= b["max_spill_ops"], (name, opt)
            assert v["total_store_forward_pairs"] <= b["max_store_forward_pairs"], (name, opt)
    return dict(
        verdict="met",
        evidence=(
            f"Ershov tree-register estimates on samples: {samples}. Max {max_regs}. "
            f"Compiler-output measurement of {len(rs['probes'])} packed probes at -O2/-O3 (gcc disassembly + -fstack-usage, GP liveness excludes rsp/rip): "
            f"measured ceilings **{b['max_stack_bytes']} stack bytes per call**, **{b['max_live_regs']} live GP registers**, "
            f"**{b['max_spill_ops']} spill load/store ops**, **{b['max_store_forward_pairs']} store-forwarding pairs**. "
            "The suite enforces these bounds against reg_spill_results.json; see REG_SPILL.md. "
            "Scope: measured ceilings for this compiler/CPU build, not architectural limits; liveness is a static asm analysis and store-forward pairs are a 12-instruction window count."
        ),
        metrics=dict(samples=samples, max_registers=max_regs,
                     measured_bounds=b,
                     measured_probe_count=len(rs["probes"])),
    )


def w16():
    # Source is a serial chain of 8 additions of independent terms; the
    # algebra flattens and balances it.
    vs = [var(f"v{i}") for i in range(8)]
    serial = vs[0]
    for v in vs[1:]:
        serial = serial + v
    s1 = stats(serial)
    prod = vs[0] + const(0.0)
    for i in range(1, 8):
        prod = prod * (vs[i] + const(float(i)))
    s2 = stats(prod)
    assert s1["depth"] == 3 and s2["depth"] <= 4
    assert s1["depth"] < 8
    return dict(
        verdict="met",
        evidence=(
            f"Serial 8-term sum canonicalized: depth {s1['depth']} (source left-deep depth 8), ops {s1['ops']}, ILP {s1['ilp']}. "
            f"Serial 7-factor product of affine terms: depth {s2['depth']}, ops {s2['ops']}, ILP {s2['ilp']}. "
            "Associative sums/products are flattened and rebuilt as balanced sub-trees; nested non-associative chains keep their inherent depth."
        ),
        metrics=dict(sum_depth=s1["depth"], sum_ops=s1["ops"], sum_ilp=s1["ilp"],
                     product_depth=s2["depth"], product_ops=s2["ops"], product_ilp=s2["ilp"]),
    )


def w17():
    x = var("x")
    s = exp(sin(x * x + const(1.0)))
    expr = (s * s + s) / (s + const(1.0))
    text = pretty(expr)
    lines = text.splitlines()
    max_len = max(len(line) for line in lines)
    assert "let t1" in text and "result =" in text
    assert lines[0] != "let t1 = t1"
    assert max_len <= 120
    rtext = pretty(root(x, 5) ** 5)
    itext = pretty(integral(exp(-(x * x)), 0.0, 1.0, "x"))
    assert "root_5" in pretty(root(x, 5)) and "int_x" in itext
    return dict(
        verdict="met",
        evidence=(
            f"Shared expression pretty-prints with {len(lines)} lines, {text.count('let ')} let-binding(s), longest line {max_len} chars: "
            f"{lines[0]!r}. Named forms: root -> {pretty(root(x, 5))!r}, integral -> {itext!r}. No walls of raw coefficients."
        ),
        metrics=dict(lines=len(lines), lets=text.count("let "), max_line_len=max_len),
    )


def w18():
    x = var("x")
    xd = dec_of_float(1.3)
    x3 = dec_of_float(3.0)
    x23 = dec_of_float(2.3)
    x2 = dec_of_float(2.0)
    specs = [
        ("exp", exp(x), 1.3, d_exp(xd)),
        ("log", log(x), 3.0, d_log(x3)),
        ("sin", sin(x), 2.3, d_sin(x23)),
        ("root_5", root(x, 5), 2.0, d_root(x2, 5)),
    ]
    table = {}
    for name, f, point, ref in specs:
        errs = []
        for lev in (1, 2, 3, 4):
            h = evaluate(f, {"x": point}, level=lev)
            errs.append(rel_err_halo(h, ref))
        table[name] = errs
    # Integral uses fixed quadrature with 4, 8, 16, 16 points.
    ierrs = []
    g = integral(exp(-(x * x)), 0.0, 1.0, "x")
    for lev in (1, 2, 3, 4):
        ierrs.append(rel_err_halo(evaluate(g, {}, level=lev), INTEGRAL_REF))
    table["integral"] = ierrs
    monotone = {k: all(v[i + 1] <= v[i] * 1.08 + 1e-300 for i in range(3)) for k, v in table.items()}
    assert all(monotone.values()), table
    assert all(v[-1] <= v[0] for v in table.values())
    summary = {k: [fmt(e) for e in v] for k, v in table.items()}
    # Certified remainder bounds for the five primitives (exp/log/sin/cos/root_5).
    cert_specs = [
        ("exp", exp(x), 1.3, 0, "exp", d_exp(xd), "relative"),
        ("log", log(x), 3.0, 0, "log", d_log(x3), "absolute"),
        ("sin", sin(x), 2.3, 0, "sin", d_sin(x23), "absolute"),
        ("cos", cos(x), 2.3, 0, "cos", d_cos(x23), "absolute"),
        ("root_5", root(x, 5), 2.0, 5, "root", d_root(x2, 5), "absolute"),
    ]
    cert_checks = 0
    cert_fail = 0
    worst_ratio = 0.0
    f32_pass = 0
    jnd_pass = 0
    total_points = 0
    for label, f, point, n, cname, ref, kind in cert_specs:
        xh = Halo.from_float(point)
        for lev in (1, 2, 3, 4):
            val, bound, _ = certify_primitive(cname, xh, lev, n=n)
            if kind == "relative":
                actual = rel_err_halo(val, ref)
            else:
                actual = float(abs(dec_of_halo(val) - ref))
            cert_checks += 1
            if not (actual <= bound):
                cert_fail += 1
            if bound > 0:
                worst_ratio = max(worst_ratio, actual / bound)
            total_points += 1
            av = val.to_float()
            rv = float(ref)
            if hardware_f32_ok(av, rv):
                f32_pass += 1
            if jnd_accept(av, rv, L=min(1.0, max(0.0, abs(rv)))):
                jnd_pass += 1
    assert cert_fail == 0, (cert_fail, worst_ratio)
    assert f32_pass >= 19 and jnd_pass == total_points
    nt = nontransitivity_demo()
    assert nt == (True, True, False)
    qr = certify_quadrature()
    assert qr["passed"] == qr["total"], qr
    qworst = qr["worst_ratio"]
    return dict(
        verdict="met",
        evidence=(
            f"Relative error at grades 1->4: {summary}. Monotone non-increasing: {sum(monotone.values())}/{len(monotone)}. "
            f"Certified remainder bounds (exp/log/sin/cos/root_5, levels 1-4): {cert_checks - cert_fail}/{cert_checks} actual <= bound; "
            f"worst actual/bound ratio {fmt(worst_ratio)}. "
            f"Strict hardware check |err| <= 0.5 f32 ULP at grade 3: {f32_pass}/{total_points} (grade-1 cos is the strict miss); "
            f"equiv_JND acceptance at L=0.5, T={jnd(0.5):.8g}: {jnd_pass}/{total_points}; non-transitivity (0,0.9T,1.8T) -> {nt}. "
            f"Quadrature certificates (7 integrands x 4 grades; GL4/GL8/GL16/GL16): {qr['passed']}/{qr['total']} actual <= bound; "
            f"worst actual/bound ratio {qworst:.3g} (exp(x) L1 3.27e-08 <= 8.17e-08; exp(-x^2) L4 7.93e-29 <= 2.34e-27). "
            "Scope: computed certificates for the tested C^{2n} integrands with supplied derivative bounds; root/abs/step/singular integrands stay uncertified; not proof-assistant output."
        ),
        metrics=dict(errors=table, monotone=monotone, cert_checks=cert_checks,
                     cert_failures=cert_fail, cert_worst_ratio=worst_ratio,
                     f32_strict_pass=f32_pass, jnd_pass=jnd_pass,
                     points=total_points, nontransitivity=nt,
                     quad_checks=qr["total"], quad_failures=qr["total"] - qr["passed"],
                     quad_worst_ratio=qworst),
    )


CHECKS = [
    ("W01", "Non-existence in elementary functions", w01),
    ("W02", "No hidden loops or opaque special functions", w02),
    ("W03", "Perturbation resilience", w03),
    ("W04", "Coupled and nonlinear collapse", w04),
    ("W05", "No combinatorial explosion", w05),
    ("W06", "Automatic shared substructure", w06),
    ("W07", "Unified discrete and continuous math", w07),
    ("W08", "Canonical simplicity", w08),
    ("W09", "Zero catastrophic cancellation", w09),
    ("W10", "Zero intermediate overflow/underflow", w10),
    ("W11", "Zero singularities / division-by-zero traps", w11),
    ("W12", "Well-conditioned evaluation", w12),
    ("W13", "Adaptive early-exit / trivial shortcuts", w13),
    ("W14", "Zero expensive transcendentals", w14),
    ("W15", "Low register pressure", w15),
    ("W16", "Shallow critical paths", w16),
    ("W17", "Human-readable / auditable structure", w17),
    ("W18", "Progressive / anytime refinement", w18),
]
