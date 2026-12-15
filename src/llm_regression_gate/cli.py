"""Command line interface and CI-compatible report outputs."""
from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from collections.abc import Sequence

from .config import POLICY_KEYS, load_config
from .core import Report, Summary, compare, load_cases


def _fmt(value: float | None) -> str:
    return "—" if value is None else f"{value:.4f}"


def _escape(name: str) -> str:
    name = html.escape(" ".join(name.splitlines()), quote=False)
    return re.sub(r"([\\|`*_\[\]~])", r"\\\1", name)


def _table(overall: Summary, slices: dict[str, Summary], *, warn: bool = False) -> list[str]:
    lines = ["| Slice | Cases | Baseline | Candidate | Delta | Lower bound | Status |",
             "| --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    rows = [("Overall", overall), *(("Overall (category)" if name == "Overall" else name, row) for name, row in slices.items())]
    for name, row in rows:
        status = f"WARN ({row['status']})" if warn and row["status"] != "PASS" else row["status"]
        lines.append(f"| {_escape(name)} | {row['n']} | {_fmt(row['baseline_mean'])} | "
                     f"{_fmt(row['candidate_mean'])} | {_fmt(row['delta'])} | "
                     f"{_fmt(row['lower_bound'])} | {status} |")
    return lines


def markdown(report: Report) -> str:
    lines = [f"# LLM regression gate: {report['status']}", "", *_table(report["overall"], report["slices"])]
    policy = report["policy"]
    lines.extend(["", f"Policy: one-sided {policy['confidence']:.1%} percentile bootstrap lower bound "
                  f"must be at least {-policy['margin']:.4f}; minimum {policy['min_cases']} cases per gate.", ""])
    for name, metric in report.get("metrics", {}).items():
        lines.extend([f"## {name} ({metric['severity']})", "", *_table(metric["overall"], metric["slices"], warn=metric["severity"] == "warn"),
                      "", f"Higher values are {'better' if metric['direction'] == 'higher' else 'worse'}. "
                      f"Lower bound is on improvement (not raw delta); minimum {-metric['margin']:g}.", ""])
    return "\n".join(lines)


def _check_paths(inputs: Sequence[Path], outputs: Sequence[Path]) -> None:
    seen = list(inputs)
    for path in outputs:
        for other in seen:
            if path.resolve() == other.resolve() or (path.exists() and other.exists() and path.samefile(other)):
                raise ValueError(f"output path overlaps another input or output: {path}")
        seen.append(path)


def _write(path: Path, content: str) -> None:
    """Replace each report atomically; never truncate an existing report on failure."""
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare paired LLM evaluation results")
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--config", type=Path, help="JSON policy file; explicit CLI flags override it")
    parser.add_argument("--margin", type=float, help="score non-inferiority margin (default: 0.03)")
    parser.add_argument("--confidence", type=float, help="one-sided confidence (default: 0.95)")
    parser.add_argument("--resamples", type=int, help="bootstrap draws (default: 2000)")
    parser.add_argument("--min-cases", type=int, help="minimum cases per gate (default: 20)")
    parser.add_argument("--seed", type=int, help="bootstrap RNG seed (default: 42)")
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    parser.add_argument("--github-summary", action="store_true", help="append Markdown to GITHUB_STEP_SUMMARY")
    args = parser.parse_args(argv)
    try:
        summary = None
        if args.github_summary:
            destination = os.environ.get("GITHUB_STEP_SUMMARY")
            if not destination:
                raise ValueError("--github-summary requires GITHUB_STEP_SUMMARY")
            summary = Path(destination)
        inputs = [args.baseline, args.candidate] + ([args.config] if args.config else [])
        outputs = [path for path in (args.json_out, args.markdown_out, summary) if path is not None]
        _check_paths(inputs, outputs)
        gate, metrics = load_config(args.config, {key: getattr(args, key) for key in POLICY_KEYS})
        report = compare(load_cases(args.baseline), load_cases(args.candidate), gate, metrics=metrics)
        rendered = markdown(report)
        if args.json_out:
            _write(args.json_out, json.dumps(report, indent=2, allow_nan=False) + "\n")
        if args.markdown_out:
            _write(args.markdown_out, rendered)
        if summary is not None:
            with summary.open("a", encoding="utf-8") as stream:
                stream.write(rendered + "\n")
        print(rendered)
        return 0 if report["status"] == "PASS" else 1
    except (OSError, ValueError, RecursionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
