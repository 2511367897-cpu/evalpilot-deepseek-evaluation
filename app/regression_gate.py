"""Compare fixed answer snapshots against one offline exact-match rubric."""

import argparse
import json
import sys
import unicodedata
from collections import Counter
from pathlib import Path


def _text(row, key, location):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{location}: {key} must be a non-empty string")
    return value


def _rows(path):
    rows = {}
    with path.open(encoding="utf-8") as file:
        for n, line in enumerate(file, 1):
            if not line.strip():
                continue
            location = f"{path}:{n}"
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"{location}: {error.msg}") from error
            if not isinstance(row, dict):
                raise ValueError(f"{location}: expected a JSON object")
            key = _text(row, "case_id", location)
            if key in rows:
                raise ValueError(f"{location}: duplicate case_id {key!r}")
            rows[key] = (row, location)
    return rows


def _normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def compare(rubric_path, baseline_path, candidate_path):
    rubric = _rows(rubric_path)
    if not rubric:
        raise ValueError("rubric contains no cases")

    snapshots = []
    for path in (baseline_path, candidate_path):
        rows = _rows(path)
        missing, extra = sorted(rubric.keys() - rows.keys()), sorted(rows.keys() - rubric.keys())
        if missing or extra:
            raise ValueError(f"{path}: missing case IDs {missing}; unexpected case IDs {extra}")
        snapshots.append({key: _text(row, "answer", loc) for key, (row, loc) in rows.items()})

    results, categories, blocking = [], {}, []
    for key, (row, location) in sorted(rubric.items()):
        category = _text(row, "category", location)
        severity = _text(row, "severity", location)
        if severity not in {"critical", "normal"}:
            raise ValueError(f"{location}: severity must be critical or normal")
        expected = row.get("expected_answers")
        if not isinstance(expected, list) or not expected or any(
            not isinstance(value, str) or not _normalize(value) for value in expected
        ):
            raise ValueError(f"{location}: expected_answers must be a non-empty list of strings")
        accepted = {_normalize(value) for value in expected}
        old, new = (snapshot[key] for snapshot in snapshots)
        old_pass, new_pass = _normalize(old) in accepted, _normalize(new) in accepted
        if old_pass and not new_pass:
            change = "regressed"
            if severity == "critical":
                blocking.append(key)
        elif not old_pass and new_pass:
            change = "improved"
        else:
            change = "unchanged_pass" if old_pass else "unchanged_fail"

        tally = categories.setdefault(category, Counter())
        tally.update({"total": 1, "baseline_passed": int(old_pass),
                      "candidate_passed": int(new_pass), "regressions": int(change == "regressed")})
        results.append({
            "case_id": key, "category": category, "severity": severity, "change": change,
            "expected_answers": expected, "rule": "normalized_exact_match",
            "baseline": {"answer": old, "passed": old_pass,
                         "evidence": "matched" if old_pass else "no_exact_match"},
            "candidate": {"answer": new, "passed": new_pass,
                          "evidence": "matched" if new_pass else "no_exact_match"},
        })

    total = len(results)
    return {
        "gate": "blocked" if blocking else "passed",
        "critical_regressions": blocking,
        "total": total,
        "baseline_pass_rate": sum(x["baseline"]["passed"] for x in results) / total,
        "candidate_pass_rate": sum(x["candidate"]["passed"] for x in results) / total,
        "categories": categories,
        "cases": results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rubric", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args(argv)
    try:
        result = compare(args.rubric, args.baseline, args.candidate)
    except (OSError, ValueError) as error:
        print(f"Invalid input: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["critical_regressions"] else 0


if __name__ == "__main__":
    sys.exit(main())
