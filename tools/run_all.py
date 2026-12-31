#!/usr/bin/env python3
"""Run all 34 criteria, write results.json, regenerate RESULTS.md, print a table."""
from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import asdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tests.harness import run_suite, summary  # noqa: E402
from tools.make_results import write_results  # noqa: E402


def main() -> int:
    t0 = time.perf_counter()
    results = run_suite()
    elapsed = round(time.perf_counter() - t0, 3)
    counts = summary(results)
    out = {
        "date": "2026-12-31",
        "command": "python3 tools/run_all.py",
        "runtime_seconds": elapsed,
        "summary": counts,
        "results": [asdict(r) for r in results],
    }
    # Keep recorded real-hardware evidence across regenerations.
    results_path = os.path.join(ROOT, "results.json")
    try:
        with open(results_path, encoding="utf-8") as f:
            old = json.load(f)
        if "real_hardware" in old:
            out["real_hardware"] = old["real_hardware"]
    except (OSError, ValueError):
        pass
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, sort_keys=False)
    write_results(out)

    width = max(len(r.id) for r in results)
    print(f"Halo Algebra test suite: {len(results)} criteria")
    print(f"{'ID':<{width}}  {'VERDICT':<8}  {'TITLE':<48}  EVIDENCE (short)")
    print("-" * 120)
    for r in results:
        ev = r.evidence.replace("\n", " ")
        if len(ev) > 95:
            ev = ev[:92] + "..."
        print(f"{r.id:<{width}}  {r.verdict:<8}  {r.title[:48]:<48}  {ev}")
    print("-" * 120)
    print("Summary:", ", ".join(f"{k}={counts.get(k, 0)}" for k in ("met", "partial", "not_met")))
    print(f"Runtime: {elapsed} s")
    print("Wrote results.json and RESULTS.md")
    return 1 if counts.get("not_met", 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
