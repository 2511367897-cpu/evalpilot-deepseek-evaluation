"""Offline demo: score the bundled example cases with the rule engine only.

No API key is needed and no network request is made. Every result is a
rule-based score from ``RubricEngine``; DeepSeek is never called here.

Usage:
    python -m app.offline_demo                       # human-readable report
    python -m app.offline_demo --json                # machine-readable JSON
    python -m app.offline_demo path/to/cases.jsonl   # your own cases
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from app.schemas import EvaluationCase
from app.services.report_service import ReportService
from app.services.rubric_engine import RubricEngine

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CASES = ROOT_DIR / "examples" / "evaluation_cases.jsonl"

SCORING_MODE = "rule_based"
MODE_NOTICE = "模式：规则评分（RubricEngine），未调用 DeepSeek，无需 API Key"


def load_cases(path: Path) -> list[tuple[EvaluationCase, str | None]]:
    """Load JSONL cases; ``expected_level`` is an optional human label."""
    cases: list[tuple[EvaluationCase, str | None]] = []
    with path.open("r", encoding="utf-8") as file:
        for line_no, line in enumerate(file, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path} 第 {line_no} 行不是合法 JSON：{exc}") from exc
            expected = data.pop("expected_level", None)
            cases.append((EvaluationCase.model_validate(data), expected))
    if not cases:
        raise ValueError(f"{path} 中没有评测样例。")
    return cases


def run_offline_demo(path: Path = DEFAULT_CASES) -> dict[str, Any]:
    engine = RubricEngine()
    rows: list[dict[str, Any]] = []
    results = []
    for case, expected in load_cases(path):
        result = engine.evaluate(case)
        results.append(result)
        rows.append(
            {
                **result.model_dump(),
                "expected_level": expected,
                "matches_expected": None if expected is None else result.level == expected,
            }
        )

    labeled = [row for row in rows if row["matches_expected"] is not None]
    return {
        "scoring_mode": SCORING_MODE,
        "deepseek_called": False,
        "notice": MODE_NOTICE,
        "source": str(path),
        "results": rows,
        "report": ReportService().build_report(results),
        "agreement": {
            "labeled": len(labeled),
            "matched": sum(1 for row in labeled if row["matches_expected"]),
            "mismatched_case_ids": [row["case_id"] for row in labeled if not row["matches_expected"]],
        },
    }


def format_text(demo: dict[str, Any]) -> str:
    lines = [
        "EvalPilot 离线演示",
        demo["notice"],
        f"样例文件：{Path(demo['source']).name}",
        "",
    ]
    for row in demo["results"]:
        lines.append(f"[{row['case_id']}] 规则分 {row['score']}/10  等级 {row['level']}")
        if row["expected_level"] is not None:
            verdict = "一致" if row["matches_expected"] else "不一致，需人工复核"
            lines.append(f"  人工标注：{row['expected_level']}（{verdict}）")
        lines.append(f"  错误类型：{', '.join(row['error_types']) or '无'}")
        for item in row["evidence"]:
            lines.append(f"  - {item}")
        lines.append("")

    report = demo["report"]
    agreement = demo["agreement"]
    lines.append(
        f"汇总：{report['total']} 条，平均规则分 {report['average_score']}，"
        f"规则通过率 {report['pass_rate']}"
    )
    lines.append(f"与人工标注一致：{agreement['matched']}/{agreement['labeled']}")
    if agreement["mismatched_case_ids"]:
        lines.append(f"不一致样例：{', '.join(agreement['mismatched_case_ids'])}")
    lines.append("说明：以上均为关键词与错误模式规则的打分，不代表 DeepSeek 或其他大模型的判断。")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="EvalPilot offline rule-based demo (no API key)")
    parser.add_argument("cases", nargs="?", default=str(DEFAULT_CASES), help="JSONL 样例文件")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    try:
        demo = run_offline_demo(Path(args.cases))
    except (OSError, ValueError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(demo, ensure_ascii=False, indent=2))
    else:
        print(format_text(demo))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
