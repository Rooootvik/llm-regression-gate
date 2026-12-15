# Changelog

## 0.2.0 — proposed release

- Correct the percentile rank calculation at exact decimal confidence boundaries.
- Validate direct Python API cases and policies; reject ambiguous JSON object keys.
- Add strict JSON configuration with explicit CLI overrides and optional latency, cost and pass-rate gates.
- Add blocking/advisory metric policies, GitHub Actions job summaries and safe report writes.
- Add adversarial tests, branch coverage, lint/type checks and distribution builds to CI.
- Preserve score-only report keys and existing CLI flags. Reject policies with fewer than one expected lower-tail bootstrap draw; reserved optional metric fields must now be valid when present.

## 0.1.0

- Initial paired score and category gates, JSON/Markdown reports, synthetic fixtures and CI dogfooding.
