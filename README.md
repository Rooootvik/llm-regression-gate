# LLM Regression Gate

Block silent prompt and model regressions in CI. A dependency-free Python CLI compares paired, scored JSONL evaluations and produces deterministic deployment decisions, JSON artifacts and Markdown summaries.

**An improving average can hide a failing slice.** In the synthetic 120-case example, overall quality rises by 2 percentage points while coding drops by 10. The aggregate gate passes; the deployment gate fails.

| Slice | Cases | Baseline | Candidate | Delta | Lower bound | Status |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Overall | 120 | 0.7000 | 0.7200 | 0.0200 | 0.0080 | PASS |
| coding | 40 | 0.7000 | 0.6000 | -0.1000 | -0.1000 | FAIL |
| factuality | 40 | 0.7000 | 0.7800 | 0.0800 | 0.0800 | PASS |
| reasoning | 40 | 0.7000 | 0.7800 | 0.0800 | 0.0800 | PASS |

Actual generated report: [blocked](examples/reports/regression.md) · [passing](examples/reports/pass.md) · [multi-metric](examples/reports/metrics.md). All fixtures are synthetic, not model benchmark results.

```mermaid
flowchart LR
    A[Baseline JSONL] --> V[Validate and pair by ID]
    B[Candidate JSONL] --> V
    V --> S[Paired score and metric differences]
    P[Policy JSON / CLI flags] --> G[Overall and category gates]
    S --> G
    G --> R[JSON and Markdown reports]
    G --> E[CI exit code 0 / 1 / 2]
```

## Quick start

Python 3.10+; run from the repository root. No runtime dependencies, API keys or network calls are required after installation.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install .
llm-gate examples/baseline.jsonl examples/candidate_pass.jsonl
llm-gate examples/baseline.jsonl examples/candidate_regression.jsonl \
  --json-out report.json --markdown-out report.md
```

The first command prints `# LLM regression gate: PASS` and exits 0; the second prints `# LLM regression gate: FAIL` and exits 1 intentionally. `python -m llm_regression_gate` is equivalent to `llm-gate`.

| Exit | Meaning |
| --- | --- |
| 0 | All blocking gates pass; advisory warnings may exist. |
| 1 | A blocking gate fails or has insufficient cases. |
| 2 | Invalid input/configuration, argument or I/O error. |

## Input contract

One JSON object per line; blank lines are ignored. Required fields:

```json
{"id":"coding-001","category":"coding","score":0.75}
```

`id` and `category` must be nonempty strings. IDs must be unique and identical across both files; categories must match for each ID. Scores must be finite numbers in [0, 1], with higher values better. Boolean scores, duplicate object keys and missing cases are errors. Unknown metadata is ignored. Input order does not affect reports. Never join on row position or silently drop missing cases.

Optional reserved fields, when present, must be valid:

```json
{"id":"coding-001","category":"coding","score":0.75,"latency_ms":320,"cost_usd":0.004,"passed":true}
```

- `latency_ms` and `cost_usd`: finite numbers in [0, 10^12]; lower is better. Use the same measurement units and method for both runs.
- `passed`: boolean, higher pass rate is better. Define pass/fail upstream; it is not inferred from score.
- Enabled metrics require a value on every paired case, including advisory metrics.

## Policy and multi-metric gates

Default score gate: margin 0.03, one-sided confidence 0.95, 2000 draws, minimum 20 cases per gate, seed 42. Existing flags override configuration values; configuration overrides defaults. Unknown config keys are rejected.

```sh
llm-gate baseline.jsonl candidate.jsonl --margin 0.03 --confidence 0.95 \
  --resamples 5000 --min-cases 30 --seed 42 --json-out report.json
```

Version-control a JSON policy to prevent threshold changes after inspecting results. For example, [`examples/policy.json`](examples/policy.json):

```json
{
  "margin": 0.03,
  "confidence": 0.95,
  "resamples": 2000,
  "min_cases": 20,
  "seed": 42,
  "metrics": {
    "latency_ms": {"margin": 20, "severity": "warn"},
    "cost_usd": {"margin": 0.001, "severity": "fail"},
    "passed": {"margin": 0.05, "severity": "fail"}
  }
}
```

```sh
llm-gate examples/baseline_metrics.jsonl examples/candidate_metrics.jsonl \
  --config examples/policy.json --markdown-out metrics.md
```

This fixture intentionally exits 1: score and cost pass, latency warns, and pass rate blocks. Margins are **absolute** in native units (20 ms, $0.001, 5 percentage points), not relative percentages. Metrics apply overall and to every category. `fail` is blocking; `warn` is advisory. Score is always blocking. Missing/invalid data is an input error regardless of severity. Per-category overrides and relative thresholds are not supported in v0.2.0.

## Statistical method

For each paired case, let improvement be candidate minus baseline (score and pass rate), or baseline minus candidate (latency and cost). Sample these paired improvements with replacement, preserving the number of cases, and compute a mean per draw. Sort the draws; take the nearest-rank lower percentile at `1 - confidence`, using decimal rank arithmetic. A gate passes when the lower bound is at least `-margin` (absolute floating-point boundary tolerance of 1e-12). Fewer than `min_cases` yields `INSUFFICIENT`. Confidence must be between 0.5 and 1 exclusive; at least 100 draws and one expected lower-tail draw are required. Prefer thousands of draws, particularly at high confidence.

The report's `delta` always means raw candidate minus baseline; `lower_bound` is on improvement. The score-only JSON retains `status`, `policy`, `overall`, and `slices`; configured metrics add `metrics` with direction, margin, severity, overall and slice results. A warning row retains its statistical `FAIL`/`INSUFFICIENT` status in JSON, while Markdown labels it `WARN`.

**Limitations:** The percentile bootstrap is approximate, assumes independent representative cases, and may be unreliable with small, discrete or degenerate samples (for example, zero observed failures does not imply zero future failure risk). It is not a proof of absolute quality. Correlated or repeated prompts need cluster-level resampling. Per-gate bounds are marginal, not simultaneous confidence intervals; requiring all predeclared blocking gates to pass is a non-inferiority decision, not a claim of simultaneous coverage. Mean latency is not tail latency. A failed gate may mean insufficient evidence rather than proven regression. No p-values, model judging, historical storage or tracing are provided. Runtime is proportional to draws × cases × enabled metrics; inputs and draws are held in memory. The seeded algorithm is deterministic for fixed input, policy and Python runtime.

## CI integration

The repository workflow checks Python 3.10–3.13, lint, strict typing, branch-enabled coverage and builds; it exercises pass, fail and invalid inputs with the installed CLI. To use in an existing GitHub Actions job after your evaluator writes the two JSONL files:

```yaml
- name: Gate candidate model
  run: |
    mkdir -p reports
    llm-gate baseline.jsonl candidate.jsonl --config policy.json \
      --json-out reports/gate.json --markdown-out reports/gate.md --github-summary
- uses: actions/upload-artifact@v4
  if: always()
  with:
    name: llm-gate-report
    path: reports/
```

Install this package before the step. `--github-summary` explicitly appends to `$GITHUB_STEP_SUMMARY`; outside Actions it requires the variable to be set. Markdown is also suitable for posting as a PR comment through your own workflow; the tool does not request write permissions or post comments. Report paths must not alias inputs or each other, and parent directories must already exist. Individual report writes are atomic; multiple destinations are not transactional. Always check the exit code rather than using a stale artifact after an input failure.

## Scope: why a standalone gate?

Use an evaluation framework or your own pipeline to run models and generate scores. Use this CLI at the deployment boundary when you already have paired scored cases and want a reproducible decision without orchestration, databases, judges, API credentials or heavyweight numerical libraries. It complements evaluation frameworks rather than replacing them.

## Development

```sh
python -m pip install -e '.[dev]'
ruff check src tests examples
mypy
python -m pytest -q --cov=llm_regression_gate --cov-branch --cov-fail-under=90
python -m build
python examples/generate.py
```

Regenerate checked-in reports using the quick-start commands with `--json-out examples/reports/{pass,regression,metrics}.json` and the corresponding `--markdown-out` path (one pair of actual paths per command). See [contributing](CONTRIBUTING.md), [changelog](CHANGELOG.md) and [license](LICENSE). CI results are only confirmed after the workflow runs on GitHub.
