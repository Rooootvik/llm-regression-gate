# LLM regression gate: FAIL

| Slice | Cases | Baseline | Candidate | Delta | Lower bound | Status |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Overall | 48 | 0.7000 | 0.7200 | 0.0200 | 0.0200 | PASS |
| coding | 24 | 0.7000 | 0.7200 | 0.0200 | 0.0200 | PASS |
| reasoning | 24 | 0.7000 | 0.7200 | 0.0200 | 0.0200 | PASS |

Policy: one-sided 95.0% percentile bootstrap lower bound must be at least -0.0300; minimum 20 cases per gate.

## cost_usd (fail)

| Slice | Cases | Baseline | Candidate | Delta | Lower bound | Status |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Overall | 48 | 0.0100 | 0.0090 | -0.0010 | 0.0010 | PASS |
| coding | 24 | 0.0100 | 0.0090 | -0.0010 | 0.0010 | PASS |
| reasoning | 24 | 0.0100 | 0.0090 | -0.0010 | 0.0010 | PASS |

Higher values are worse. Lower bound is on improvement (not raw delta); minimum -0.001.

## latency_ms (warn)

| Slice | Cases | Baseline | Candidate | Delta | Lower bound | Status |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Overall | 48 | 100.0000 | 150.0000 | 50.0000 | -50.0000 | WARN (FAIL) |
| coding | 24 | 100.0000 | 150.0000 | 50.0000 | -50.0000 | WARN (FAIL) |
| reasoning | 24 | 100.0000 | 150.0000 | 50.0000 | -50.0000 | WARN (FAIL) |

Higher values are worse. Lower bound is on improvement (not raw delta); minimum -20.

## passed (fail)

| Slice | Cases | Baseline | Candidate | Delta | Lower bound | Status |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Overall | 48 | 1.0000 | 0.9167 | -0.0833 | -0.1458 | FAIL |
| coding | 24 | 1.0000 | 0.8333 | -0.1667 | -0.2917 | FAIL |
| reasoning | 24 | 1.0000 | 1.0000 | 0.0000 | 0.0000 | PASS |

Higher values are better. Lower bound is on improvement (not raw delta); minimum -0.05.
