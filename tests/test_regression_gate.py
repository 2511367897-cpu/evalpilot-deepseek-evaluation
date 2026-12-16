import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "regression_gate"


def run_gate(candidate, rubric=EXAMPLES / "rubric.jsonl"):
    return subprocess.run(
        [sys.executable, "-m", "app.regression_gate",
         str(rubric), str(EXAMPLES / "baseline.jsonl"), str(candidate)],
        cwd=ROOT, text=True, capture_output=True, check=False,
    )


def test_critical_regression_blocks_despite_equal_aggregate_rates():
    process = run_gate(EXAMPLES / "candidate.jsonl")
    assert process.returncode == 1, process.stderr
    report = json.loads(process.stdout)
    assert report["baseline_pass_rate"] == report["candidate_pass_rate"] == 0.5
    assert report["critical_regressions"] == ["distance_001"]
    cases = {row["case_id"]: row for row in report["cases"]}
    critical = cases["distance_001"]
    assert critical["baseline"]["answer"] == "2000 米"
    assert critical["candidate"] == {
        "answer": "200 米", "passed": False, "evidence": "no_exact_match"
    }
    assert "2000 米" in critical["expected_answers"]
    assert critical["rule"] == "normalized_exact_match"
    assert cases["calendar_001"]["change"] == "improved"
    assert report["categories"]["单位换算"]["regressions"] == 1


def test_identical_snapshot_passes_even_with_preexisting_failures():
    process = run_gate(EXAMPLES / "baseline.jsonl")
    assert process.returncode == 0, process.stderr
    report = json.loads(process.stdout)
    assert report["gate"] == "passed"
    assert report["baseline_pass_rate"] == report["candidate_pass_rate"] == 0.5


@pytest.mark.parametrize("variant, expected", [
    ("missing", "missing case IDs ['calendar_001']"),
    ("extra", "unexpected case IDs ['extra']"),
    ("duplicate", "duplicate case_id"),
    ("malformed", "Invalid input:"),
])
def test_rejects_bad_snapshot(tmp_path, variant, expected):
    lines = (EXAMPLES / "baseline.jsonl").read_text(encoding="utf-8").splitlines()
    if variant == "missing":
        lines.pop()
    elif variant == "extra":
        lines.append('{"case_id":"extra","answer":"extra"}')
    elif variant == "duplicate":
        lines.append(lines[0])
    else:
        lines.append("{invalid")
    candidate = tmp_path / "candidate.jsonl"
    candidate.write_text("\n".join(lines), encoding="utf-8")
    process = run_gate(candidate)
    assert process.returncode == 2
    assert expected in process.stderr
    assert not process.stdout
