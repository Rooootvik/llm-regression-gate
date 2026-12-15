import json
import random
import subprocess
import sys
from pathlib import Path
from statistics import fmean

import pytest

from llm_regression_gate.cli import main, markdown
from llm_regression_gate.core import Case, Gate, MetricPolicy, compare, load_cases

EX = Path(__file__).resolve().parents[1] / "examples"
GATE = Gate(resamples=100, min_cases=2)
ARGS = [str(EX / "baseline.jsonl"), str(EX / "candidate_pass.jsonl"), "--resamples", "100"]


@pytest.mark.parametrize("text", ["", "\n  \n", "{", "[]", "null", "{}", '{"id":"a","id":"b","category":"x","score":0.5}', '{"id":"a","category":"x","score":Infinity}', '{"id":"a","category":"x","score":-Infinity}', '{"id":"a","category":"x","score":0.5,"latency_ms":null}', '{"id":"a","category":"x","score":0.5,"passed":1}', '{"id":"a","category":"x","score":0.5,"cost_usd":-1}'])
def test_invalid_jsonl(tmp_path, text):
    path = tmp_path / "bad.jsonl"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="bad.jsonl"):
        load_cases(path)


@pytest.mark.parametrize("score", [float("inf"), float("nan"), True, -0.1, 1.1])
def test_direct_case_validation(score):
    with pytest.raises(ValueError, match="score must"):
        Case(score, "x")


@pytest.mark.parametrize("kwargs", [{"resamples": 100.5}, {"min_cases": True}, {"seed": "42"}, {"confidence": .999, "resamples": 100}, {"margin": float("nan")}])
def test_strict_policy(kwargs):
    with pytest.raises(ValueError):
        Gate(**kwargs)


def test_exact_percentile_rank():
    # Use an independent enumeration of the seeded bootstrap, not the implementation's rank.
    a = {str(i): Case(.5, "x") for i in range(20)}
    b = {str(i): Case(.5 + i / 100, "x") for i in range(20)}
    differences = [b[key].score - a[key].score for key in sorted(a)]
    rng = random.Random(42)
    draws = sorted(fmean(rng.choices(differences, k=20)) for _ in range(100))
    assert draws[4] != draws[5]
    assert compare(a, b, GATE)["overall"]["lower_bound"] == draws[4]


def test_empty_and_bad_api_ids():
    with pytest.raises(ValueError, match="no paired cases"):
        compare({}, {}, GATE)
    with pytest.raises(ValueError, match="id must"):
        compare({"": Case(.5, "x")}, {"": Case(.5, "x")}, GATE)


def test_metric_direction_and_severity():
    a = {str(i): Case(.5, "x", 100, .02, True) for i in range(4)}
    b = {str(i): Case(.5, "x", 150, .01, False) for i in range(4)}
    policies = {"latency_ms": MetricPolicy(20, "warn"), "cost_usd": MetricPolicy(0), "passed": MetricPolicy(0, "warn")}
    report = compare(a, b, GATE, metrics=policies)
    assert report["status"] == "PASS"
    assert report["metrics"]["latency_ms"]["overall"]["delta"] == 50
    assert report["metrics"]["latency_ms"]["overall"]["lower_bound"] == -50
    assert report["metrics"]["cost_usd"]["overall"]["status"] == "PASS"
    assert report["metrics"]["passed"]["overall"]["status"] == "FAIL"
    assert "WARN (FAIL)" in markdown(report)
    policies["latency_ms"] = MetricPolicy(20)
    assert compare(a, b, GATE, metrics=policies)["status"] == "FAIL"
    assert compare(a, b, GATE, metrics={"passed": MetricPolicy(0)})["status"] == "FAIL"


def test_metric_slice_regression():
    a = {str(i): Case(.5, "x" if i < 4 else "y", 100) for i in range(8)}
    b = {str(i): Case(.5, "x" if i < 4 else "y", 130 if i < 4 else 40) for i in range(8)}
    report = compare(a, b, GATE, metrics={"latency_ms": MetricPolicy(25)})
    assert report["metrics"]["latency_ms"]["overall"]["status"] == "PASS"
    assert report["metrics"]["latency_ms"]["slices"]["x"]["status"] == "FAIL"
    assert report["status"] == "FAIL"


def test_metric_missing_even_when_warn():
    a = {"a": Case(.5, "x")}
    with pytest.raises(ValueError, match="missing metric"):
        compare(a, a, GATE, metrics={"latency_ms": MetricPolicy(20, "warn")})
    with pytest.raises(ValueError, match="passed margin"):
        compare(a, a, GATE, metrics={"passed": MetricPolicy(2)})
    with pytest.raises(ValueError, match="unknown metric"):
        compare(a, a, GATE, metrics={"unknown": MetricPolicy(1)})


def test_config_precedence(tmp_path):
    config = tmp_path / "policy.json"
    config.write_text(json.dumps({"margin": .2, "resamples": 100, "min_cases": 20}), encoding="utf-8")
    out = tmp_path / "out.json"
    assert main([*ARGS, "--config", str(config), "--margin", "0.04", "--json-out", str(out)]) == 0
    report = json.loads(out.read_text())
    assert report["policy"]["margin"] == .04
    assert set(report) == {"status", "policy", "overall", "slices"}
    assert main([*ARGS, "--config", str(config), "--json-out", str(out)]) == 0
    assert json.loads(out.read_text())["policy"]["margin"] == .2


@pytest.mark.parametrize("raw", ['[]', '{', '{"margin":0.1,"margin":0.2}', '{"min_case":2}', '{"metrics":[]}', '{"metrics":{"foo":{"margin":1}}}', '{"metrics":{"passed":{}}}', '{"metrics":{"passed":{"margin":0,"severity":"ignore"}}}', '{"min_cases":true}', '{"margin":null}'])
def test_invalid_config(tmp_path, raw):
    path = tmp_path / "config.json"
    path.write_text(raw, encoding="utf-8")
    assert main([*ARGS, "--config", str(path)]) == 2


def test_config_metric_cli(tmp_path):
    a, b, config, out = [tmp_path / name for name in ("a.jsonl", "b.jsonl", "config.json", "out.json")]
    for path, latency in ((a, 10), (b, 30)):
        path.write_text("".join(json.dumps({"id": str(i), "category": "x", "score": .5, "latency_ms": latency}) + "\n" for i in range(2)))
    config.write_text('{"min_cases":2,"resamples":100,"metrics":{"latency_ms":{"margin":5}}}')
    assert main([str(a), str(b), "--config", str(config), "--json-out", str(out)]) == 1
    assert json.loads(out.read_text())["metrics"]["latency_ms"]["overall"]["status"] == "FAIL"


def test_summary_append_and_missing_env(tmp_path, monkeypatch):
    path = tmp_path / "summary.md"
    path.write_text("existing\n")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(path))
    assert main([*ARGS, "--github-summary"]) == 0
    assert path.read_text().startswith("existing\n# LLM regression gate: PASS")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY")
    assert main([*ARGS, "--github-summary"]) == 2


def test_no_input_overwrite_or_output_alias(tmp_path):
    baseline = tmp_path / "base.jsonl"
    data = (EX / "baseline.jsonl").read_bytes()
    baseline.write_bytes(data)
    args = [str(baseline), *ARGS[1:]]
    assert main([*args, "--json-out", str(baseline)]) == 2
    alias = tmp_path / "alias"
    alias.hardlink_to(baseline)
    assert main([*args, "--markdown-out", str(alias)]) == 2
    out = tmp_path / "report"
    assert main([*args, "--json-out", str(out), "--markdown-out", str(out)]) == 2
    assert not out.exists()
    assert baseline.read_bytes() == data
    assert main([*args, "--json-out", str(tmp_path / "absent" / "report")]) == 2


def test_markdown_escaping():
    a = {str(i): Case(.5, "<img> | **x**\nnext") for i in range(2)}
    rendered = markdown(compare(a, a, GATE))
    assert "&lt;img&gt; \\| \\*\\*x\\*\\* next" in rendered
    assert "<img>" not in rendered


def test_module_entrypoint():
    root = EX.parent
    import os
    env = dict(os.environ, PYTHONPATH=str(root / "src"))
    for fixture, expected in (("candidate_pass.jsonl", 0), ("candidate_regression.jsonl", 1), ("missing.jsonl", 2)):
        result = subprocess.run([sys.executable, "-m", "llm_regression_gate", str(EX / "baseline.jsonl"), str(EX / fixture), "--resamples", "100"], env=env, capture_output=True, text=True, check=False)
        assert result.returncode == expected
        assert "Traceback" not in result.stderr


def test_invalid_optional_api_fields():
    with pytest.raises(ValueError, match="passed must"):
        Case(.5, "x", passed=1)
    with pytest.raises(ValueError, match="latency_ms must"):
        Case(.5, "x", latency_ms=float("inf"))
    with pytest.raises(ValueError, match="severity"):
        MetricPolicy(1, "ignore")
