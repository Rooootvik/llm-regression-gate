import json
from pathlib import Path
import pytest
from llm_regression_gate.core import Case, Gate, compare, load_cases
from llm_regression_gate.cli import main

EX = Path(__file__).resolve().parents[1] / "examples"
POLICY = Gate(resamples=200, min_cases=20)


def test_pass():
    report = compare(load_cases(EX / "baseline.jsonl"), load_cases(EX / "candidate_pass.jsonl"), POLICY)
    assert report["status"] == "PASS"
    assert report["overall"]["delta"] == pytest.approx(.02)


def test_slice_regression_hidden_by_overall():
    report = compare(load_cases(EX / "baseline.jsonl"), load_cases(EX / "candidate_regression.jsonl"), POLICY)
    assert report["overall"]["status"] == "PASS"
    assert report["overall"]["delta"] == pytest.approx(.02)
    assert report["slices"]["coding"]["delta"] == pytest.approx(-.1)
    assert report["slices"]["coding"]["status"] == "FAIL"
    assert report["status"] == "FAIL"


def test_pairing_is_order_independent():
    a = load_cases(EX / "baseline.jsonl")
    b = load_cases(EX / "candidate_regression.jsonl")
    assert compare(a, b, POLICY) == compare(dict(reversed(list(a.items()))), b, POLICY)


def test_mismatched_ids():
    with pytest.raises(ValueError, match="case IDs differ"):
        compare({"a": Case(.5, "x")}, {"b": Case(.5, "x")}, POLICY)


def test_category_change():
    with pytest.raises(ValueError, match="category changed"):
        compare({"a": Case(.5, "x")}, {"a": Case(.5, "y")}, POLICY)


def test_small_slice_fails_closed():
    a = {str(i): Case(.5, "rare" if i == 0 else "common") for i in range(30)}
    r = compare(a, a, POLICY)
    assert r["overall"]["status"] == "PASS"
    assert r["slices"]["rare"]["status"] == "INSUFFICIENT"
    assert r["status"] == "FAIL"


def test_margin_boundary():
    a = {str(i): Case(.8, "x") for i in range(20)}
    b = {str(i): Case(.77, "x") for i in range(20)}
    assert compare(a, b, POLICY)["status"] == "PASS"


def test_uncertain_no_regression_is_not_proof_of_noninferiority():
    a = {str(i): Case(.5, "x") for i in range(20)}
    b = {str(i): Case(0 if i % 2 else 1, "x") for i in range(20)}
    r = compare(a, b, POLICY)
    assert r["overall"]["delta"] == 0
    assert r["overall"]["lower_bound"] < -.03
    assert r["status"] == "FAIL"


@pytest.mark.parametrize("score", [True, -1, 1.1, float("nan"), "0.5", None])
def test_invalid_score(tmp_path, score):
    p = tmp_path / "bad.jsonl"
    p.write_text(json.dumps(dict(id="a", category="x", score=score)))
    with pytest.raises(ValueError, match="score must"):
        load_cases(p)


def test_duplicate_id(tmp_path):
    p = tmp_path / "bad.jsonl"
    row = json.dumps(dict(id="a", category="x", score=.5))
    p.write_text(row + "\n" + row)
    with pytest.raises(ValueError, match="duplicate id"):
        load_cases(p)


def test_cli_reports_and_exit_codes(tmp_path):
    args = [str(EX / "baseline.jsonl"), str(EX / "candidate_regression.jsonl"), "--resamples", "200"]
    out = tmp_path / "report.json"
    md = tmp_path / "report.md"
    assert main(args + ["--json-out", str(out), "--markdown-out", str(md)]) == 1
    assert json.loads(out.read_text())["status"] == "FAIL"
    assert "coding" in md.read_text()
    assert main([str(EX / "baseline.jsonl"), str(EX / "candidate_pass.jsonl"), "--resamples", "200"]) == 0
    assert main([str(EX / "baseline.jsonl"), str(tmp_path / "missing.jsonl")]) == 2


@pytest.mark.parametrize("kwargs", [{"margin": -1}, {"confidence": 1}, {"resamples": 10}, {"min_cases": 1}])
def test_invalid_policy(kwargs):
    with pytest.raises(ValueError):
        Gate(**kwargs)
