# Contributing

Use Python 3.10 or later. From the repository root:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
ruff check src tests examples
mypy
python -m pytest -q --cov=llm_regression_gate --cov-branch --cov-fail-under=90
python -m build
```

For bug fixes, add a minimal failing test before changing the implementation. For statistical changes, explain the estimator, assumptions, decision rule and boundary cases; include an independently calculated expectation. For report changes, preserve existing score-only keys or explicitly document migration. Run `python examples/generate.py` and regenerate affected reports using the README commands. Never commit private model outputs or credentials. Keep runtime dependencies at zero unless a concrete correctness or maintenance need justifies one.
