"""Validate paired cases and evaluate one-sided bootstrap non-inferiority."""
from __future__ import annotations

import json
import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from statistics import fmean
from typing import Literal, TypedDict

Status = Literal["PASS", "FAIL", "INSUFFICIENT"]
Severity = Literal["fail", "warn"]
Metric = Literal["latency_ms", "cost_usd", "passed"]
METRICS: tuple[Metric, ...] = ("latency_ms", "cost_usd", "passed")
MAX_MEASUREMENT = 1e12


def _number(value: object, name: str, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= maximum:
        raise ValueError(f"{name} must be a finite number in [0, {maximum:g}]")
    return float(value)


def _label(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")
    return value


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject ambiguous JSON objects instead of silently keeping the last key."""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


@dataclass(frozen=True)
class Case:
    score: float
    category: str
    latency_ms: float | None = None
    cost_usd: float | None = None
    passed: bool | None = None

    def __post_init__(self) -> None:
        _number(self.score, "score", 1)
        _label(self.category, "category")
        for name, value in (("latency_ms", self.latency_ms), ("cost_usd", self.cost_usd)):
            if value is not None:
                _number(value, name, MAX_MEASUREMENT)
        if self.passed is not None and not isinstance(self.passed, bool):
            raise ValueError("passed must be a boolean")


@dataclass(frozen=True)
class Gate:
    margin: float = 0.03
    confidence: float = 0.95
    resamples: int = 2000
    min_cases: int = 20
    seed: int = 42

    def __post_init__(self) -> None:
        _number(self.margin, "margin", 1)
        _number(self.confidence, "confidence", 1)
        if not 0.5 < self.confidence < 1:
            raise ValueError("confidence must be in (0.5, 1)")
        for name, value, minimum in (("resamples", self.resamples, 100), ("min-cases", self.min_cases, 2)):
            if type(value) is not int or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")
        if type(self.seed) is not int:
            raise ValueError("seed must be an integer")
        if self.tail_draws < 1:
            raise ValueError("confidence and resamples must provide at least one lower-tail draw")

    @property
    def tail_draws(self) -> Decimal:
        return (Decimal(1) - Decimal(str(self.confidence))) * self.resamples


@dataclass(frozen=True)
class MetricPolicy:
    margin: float
    severity: Severity = "fail"

    def __post_init__(self) -> None:
        _number(self.margin, "metric margin", MAX_MEASUREMENT)
        if self.severity not in ("fail", "warn"):
            raise ValueError("severity must be fail or warn")


class Summary(TypedDict):
    n: int
    baseline_mean: float
    candidate_mean: float
    delta: float
    lower_bound: float | None
    status: Status


class PolicyReport(TypedDict):
    margin: float
    confidence: float
    resamples: int
    min_cases: int
    seed: int


class MetricReport(TypedDict):
    margin: float
    severity: Severity
    direction: Literal["higher", "lower"]
    overall: Summary
    slices: dict[str, Summary]


class BaseReport(TypedDict):
    status: Literal["PASS", "FAIL"]
    policy: PolicyReport
    overall: Summary
    slices: dict[str, Summary]


class Report(BaseReport, total=False):
    metrics: dict[Metric, MetricReport]


def load_cases(path: str | Path) -> dict[str, Case]:
    cases: dict[str, Case] = {}
    with Path(path).open(encoding="utf-8") as source:
        for number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line, object_pairs_hook=unique_object)
                if not isinstance(row, dict):
                    raise ValueError("each line must be a JSON object")
                case_id = _label(row["id"], "id")
                if case_id in cases:
                    raise ValueError(f"duplicate id: {case_id!r}")
                passed = row.get("passed")
                if "passed" in row and not isinstance(passed, bool):
                    raise ValueError("passed must be a boolean")
                cases[case_id] = Case(
                    _number(row["score"], "score", 1), _label(row["category"], "category"),
                    _number(row["latency_ms"], "latency_ms", MAX_MEASUREMENT) if "latency_ms" in row else None,
                    _number(row["cost_usd"], "cost_usd", MAX_MEASUREMENT) if "cost_usd" in row else None,
                    passed,
                )
            except (ValueError, KeyError, TypeError, RecursionError) as exc:
                raise ValueError(f"{path}:{number}: {exc}") from exc
    if not cases:
        raise ValueError(f"{path}: no cases")
    return cases


def _summarise(before: Sequence[float], after: Sequence[float], gate: Gate,
               margin: float, *, higher: bool = True) -> Summary:
    differences = [b - a for a, b in zip(before, after, strict=True)]
    delta = fmean(differences)
    result: Summary = {"n": len(before), "baseline_mean": fmean(before),
                       "candidate_mean": fmean(after), "delta": delta,
                       "lower_bound": None, "status": "INSUFFICIENT"}
    if len(before) < gate.min_cases:
        return result
    improvements = differences if higher else [-d for d in differences]
    rng = random.Random(gate.seed)
    samples = sorted(fmean(rng.choices(improvements, k=len(before))) for _ in range(gate.resamples))
    # Exact decimal rank avoids ceil(5.000000000000004) at common confidence levels.
    lower = samples[math.ceil(gate.tail_draws) - 1]
    result["lower_bound"] = lower
    result["status"] = "PASS" if lower >= -margin or math.isclose(
        lower, -margin, rel_tol=0, abs_tol=1e-12) else "FAIL"
    return result


def _values(cases: Mapping[str, Case], ids: Sequence[str], metric: Metric | Literal["score"]) -> list[float]:
    values: list[float] = []
    for case_id in ids:
        case = cases[case_id]
        value = case.score if metric == "score" else (
            case.latency_ms if metric == "latency_ms" else case.cost_usd if metric == "cost_usd" else case.passed)
        if value is None:
            raise ValueError(f"missing metric {metric!r} for case {case_id!r}")
        values.append(float(value))
    return values


DEFAULT_GATE = Gate()


def compare(baseline: Mapping[str, Case], candidate: Mapping[str, Case], gate: Gate = DEFAULT_GATE, *,
            metrics: Mapping[Metric, MetricPolicy] | None = None) -> Report:
    for cases in (baseline, candidate):
        for case_id in cases:
            _label(case_id, "id")
    missing = sorted(baseline.keys() - candidate.keys())
    extra = sorted(candidate.keys() - baseline.keys())
    if missing or extra:
        raise ValueError(f"case IDs differ: missing ({len(missing)})={missing[:5]}, extra ({len(extra)})={extra[:5]}")
    if not baseline:
        raise ValueError("no paired cases")
    ids = sorted(baseline)
    groups: dict[str, list[str]] = {}
    for case_id in ids:
        category = baseline[case_id].category
        if category != candidate[case_id].category:
            raise ValueError(f"category changed for case {case_id!r}")
        groups.setdefault(category, []).append(case_id)
    policies = metrics or {}
    for metric, policy in policies.items():
        if metric not in METRICS:
            raise ValueError(f"unknown metric: {metric!r}")
        if metric == "passed" and policy.margin > 1:
            raise ValueError("passed margin must be in [0, 1]")
        # Validate completeness even when a slice would be insufficient.
        _values(baseline, ids, metric)
        _values(candidate, ids, metric)

    def summaries(metric: Metric | Literal["score"], margin: float, higher: bool) -> tuple[Summary, dict[str, Summary]]:
        def run(keys: list[str]) -> Summary:
            return _summarise(_values(baseline, keys, metric), _values(candidate, keys, metric), gate, margin, higher=higher)
        return run(ids), {name: run(keys) for name, keys in sorted(groups.items())}

    overall, slices = summaries("score", gate.margin, True)
    passed = all(row["status"] == "PASS" for row in [overall, *slices.values()])
    metric_reports: dict[Metric, MetricReport] = {}
    for metric, policy in sorted(policies.items()):
        higher = metric == "passed"
        metric_overall, metric_slices = summaries(metric, policy.margin, higher)
        metric_reports[metric] = {"margin": policy.margin, "severity": policy.severity,
                                  "direction": "higher" if higher else "lower",
                                  "overall": metric_overall, "slices": metric_slices}
        if policy.severity == "fail" and any(row["status"] != "PASS" for row in [metric_overall, *metric_slices.values()]):
            passed = False
    report: Report = {"status": "PASS" if passed else "FAIL", "policy": {
        "margin": gate.margin, "confidence": gate.confidence, "resamples": gate.resamples,
        "min_cases": gate.min_cases, "seed": gate.seed}, "overall": overall, "slices": slices}
    if metric_reports:
        report["metrics"] = metric_reports
    return report
