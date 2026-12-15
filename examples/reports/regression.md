# LLM regression gate: FAIL

| Slice | Cases | Baseline | Candidate | Delta | Lower bound | Status |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Overall | 120 | 0.7000 | 0.7200 | 0.0200 | 0.0080 | PASS |
| coding | 40 | 0.7000 | 0.6000 | -0.1000 | -0.1000 | FAIL |
| factuality | 40 | 0.7000 | 0.7800 | 0.0800 | 0.0800 | PASS |
| reasoning | 40 | 0.7000 | 0.7800 | 0.0800 | 0.0800 | PASS |

Policy: one-sided 95.0% percentile bootstrap lower bound must be at least -0.0300; minimum 20 cases per gate.
