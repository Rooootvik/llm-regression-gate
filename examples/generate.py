"""Generate synthetic paired scores; no model or API is used."""
import json
from pathlib import Path

root = Path(__file__).parent
rows = {name: [] for name in ("baseline", "candidate_pass", "candidate_regression")}
for category in ("coding", "reasoning", "factuality"):
    for i in range(40):
        score = 0.60 + (i % 5) * 0.05
        for name, delta in (("baseline", 0), ("candidate_pass", 0.02),
                            ("candidate_regression", -0.10 if category == "coding" else 0.08)):
            rows[name].append(dict(id=f"{category}-{i:03d}", category=category, score=round(score + delta, 4)))
for name, data in rows.items():
    (root / f"{name}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in data), encoding="utf-8")

# Independent multi-metric example: score improves, latency warns, coding pass rate blocks.
metric_rows = {name: [] for name in ("baseline_metrics", "candidate_metrics")}
for category in ("coding", "reasoning"):
    for i in range(24):
        for name in metric_rows:
            candidate = name == "candidate_metrics"
            metric_rows[name].append(dict(
                id=f"{category}-{i:03d}", category=category,
                score=.72 if candidate else .70,
                latency_ms=150 if candidate else 100,
                cost_usd=.009 if candidate else .01,
                passed=not (candidate and category == "coding" and i < 4),
            ))
for name, data in metric_rows.items():
    (root / f"{name}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in data), encoding="utf-8")
