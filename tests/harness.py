"""Test runner for the 33 acceptance criteria."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import traceback

from tests.criteria_weak import CHECKS as WEAK_CHECKS
from tests.criteria_strength import CHECKS as STRENGTH_CHECKS

VALID = ("met", "partial", "not_met")


@dataclass
class Result:
    id: str
    kind: str
    title: str
    verdict: str
    evidence: str
    metrics: dict


def run_suite() -> list[Result]:
    results: list[Result] = []
    for kind, checks in (("weakness", WEAK_CHECKS), ("strength", STRENGTH_CHECKS)):
        for cid, title, fn in checks:
            try:
                out = fn()
                verdict = out["verdict"]
                if verdict not in VALID:
                    raise ValueError(f"bad verdict {verdict!r}")
                results.append(Result(cid, kind, title, verdict, out["evidence"], out.get("metrics", {})))
            except Exception as exc:  # a failed assertion is a not_met verdict
                tb = traceback.format_exc(limit=4)
                results.append(Result(
                    cid, kind, title, "not_met",
                    f"ERROR {type(exc).__name__}: {exc}",
                    {"error": str(exc), "traceback": tb},
                ))
    return results


def summary(results: list[Result]) -> dict:
    out = {}
    for r in results:
        out[r.verdict] = out.get(r.verdict, 0) + 1
    return out
