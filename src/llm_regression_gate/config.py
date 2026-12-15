"""Strict JSON configuration; explicit CLI options override score policy."""
from __future__ import annotations

import json
from pathlib import Path
from typing import cast

from .core import METRICS, Gate, Metric, MetricPolicy, Severity, unique_object

DEFAULTS = Gate()
POLICY_KEYS = {"margin", "confidence", "resamples", "min_cases", "seed"}


def load_config(path: Path | None, overrides: dict[str, object]) -> tuple[Gate, dict[Metric, MetricPolicy]]:
    raw = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object) if path else {}
    if not isinstance(raw, dict):
        raise ValueError("config must be a JSON object")
    unknown = raw.keys() - POLICY_KEYS - {"metrics"}
    if unknown:
        raise ValueError(f"unknown config keys: {sorted(unknown)}")
    values = {key: overrides[key] if overrides.get(key) is not None else raw.get(key, getattr(DEFAULTS, key))
              for key in POLICY_KEYS}
    # Gate performs runtime validation; casts only describe the validated contract.
    gate = Gate(margin=cast(float, values["margin"]), confidence=cast(float, values["confidence"]),
                resamples=cast(int, values["resamples"]), min_cases=cast(int, values["min_cases"]),
                seed=cast(int, values["seed"]))
    metrics = raw.get("metrics", {})
    if not isinstance(metrics, dict):
        raise ValueError("metrics must be a JSON object")
    policies: dict[Metric, MetricPolicy] = {}
    for name, policy in metrics.items():
        if name not in METRICS:
            raise ValueError(f"unknown metric: {name!r}")
        if not isinstance(policy, dict) or "margin" not in policy or policy.keys() - {"margin", "severity"}:
            raise ValueError(f"metric {name!r} requires margin and optional severity")
        policies[cast(Metric, name)] = MetricPolicy(cast(float, policy["margin"]), cast(Severity, policy.get("severity", "fail")))
    return gate, policies
