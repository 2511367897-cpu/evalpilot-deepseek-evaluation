import json

import pytest

from app import offline_demo
from app.services import deepseek_client


@pytest.fixture(autouse=True)
def forbid_deepseek(monkeypatch):
    """The offline demo must work without a key and must never reach DeepSeek."""
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    def fail(*args, **kwargs):
        raise AssertionError("offline demo must not call DeepSeek")

    monkeypatch.setattr(deepseek_client, "urlopen", fail)
    monkeypatch.setattr(deepseek_client.DeepSeekClient, "review", fail)


def test_demo_scores_three_bundled_cases_with_rules_only():
    demo = offline_demo.run_offline_demo()

    assert demo["scoring_mode"] == "rule_based"
    assert demo["deepseek_called"] is False
    assert "未调用 DeepSeek" in demo["notice"]
    assert [row["case_id"] for row in demo["results"]] == ["prime_001", "prime_002", "prime_003"]
    assert demo["report"]["total"] == 3


def test_demo_results_are_deterministic_rule_scores():
    rows = {row["case_id"]: row for row in offline_demo.run_offline_demo()["results"]}

    assert (rows["prime_001"]["score"], rows["prime_001"]["level"]) == (10, "pass")
    assert (rows["prime_002"]["score"], rows["prime_002"]["level"]) == (0, "fail")
    assert "logic_error" in rows["prime_002"]["error_types"]


def test_demo_flags_disagreement_with_human_label():
    demo = offline_demo.run_offline_demo()

    # prime_003 is labeled "partial" but only matches keywords, so the rules pass it.
    assert demo["agreement"] == {
        "labeled": 3,
        "matched": 2,
        "mismatched_case_ids": ["prime_003"],
    }


def test_cli_text_output_labels_rule_scoring(capsys):
    assert offline_demo.main([]) == 0
    out = capsys.readouterr().out

    assert "规则评分" in out
    assert "未调用 DeepSeek" in out
    assert "与人工标注一致：2/3" in out


def test_cli_json_output_is_valid(capsys):
    assert offline_demo.main(["--json"]) == 0
    data = json.loads(capsys.readouterr().out)

    assert data["deepseek_called"] is False
    assert len(data["results"]) == 3


def test_cli_reports_bad_input(tmp_path, capsys):
    bad = tmp_path / "cases.jsonl"
    bad.write_text("not json\n", encoding="utf-8")

    assert offline_demo.main([str(bad)]) == 1
    assert "不是合法 JSON" in capsys.readouterr().err
