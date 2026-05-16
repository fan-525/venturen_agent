import argparse
import json
import os
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Set

from hypergraph.consistency_check import checker


TARGET_RULES = ["H5", "H6", "H7"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="H5/H6/H7 规则优化回放对比报告")
    parser.add_argument("--dataset", default="data/eval/h567_optimization_samples.json")
    parser.add_argument("--output", default="docs/H567_OPTIMIZE_REPORT.md")
    return parser.parse_args()


def load_dataset(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError("dataset must be list")
    return data


def evaluate(dataset: List[Dict[str, Any]]) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    trigger_before = Counter()
    trigger_after = Counter()
    miss_before = Counter()
    miss_after = Counter()

    total_expected = 0
    total_correct_after = 0
    total_correct_before = 0

    for sample in dataset:
        text = sample.get("text", "")
        track = sample.get("track", "default")
        expected = set(sample.get("expected_rules", []))
        total_expected += len(expected)

        before_ids = {item.get("rule_id") for item in checker.old_check_consistency({"text": text})}
        after_ids = {item.get("rule_id") for item in checker.check_consistency({"text": text, "track": track})}

        for rid in before_ids:
            trigger_before[rid] += 1
        for rid in after_ids:
            trigger_after[rid] += 1

        for rid in TARGET_RULES:
            if rid in expected and rid not in before_ids:
                miss_before[rid] += 1
            if rid in expected and rid not in after_ids:
                miss_after[rid] += 1

        total_correct_before += len(expected & before_ids)
        total_correct_after += len(expected & after_ids)

        rows.append(
            {
                "sample_id": sample.get("sample_id", ""),
                "track": track,
                "expected": sorted(list(expected)),
                "before": sorted(list(before_ids)),
                "after": sorted(list(after_ids)),
                "before_hit": expected.issubset(before_ids),
                "after_hit": expected.issubset(after_ids)
            }
        )

    expected_per_rule = Counter()
    for sample in dataset:
        for rid in sample.get("expected_rules", []):
            if rid in TARGET_RULES:
                expected_per_rule[rid] += 1

    leak_before = {}
    leak_after = {}
    for rid in TARGET_RULES:
        exp = expected_per_rule[rid]
        leak_before[rid] = (miss_before[rid] / exp * 100) if exp else 0.0
        leak_after[rid] = (miss_after[rid] / exp * 100) if exp else 0.0

    all_after_predict = 0
    all_after_total = 0
    for row in rows:
        expected = set(row["expected"])
        predicted = set(row["after"])
        for rid in TARGET_RULES:
            if rid in predicted:
                all_after_predict += 1
                if rid in expected:
                    all_after_total += 1
    precision_after = (all_after_total / all_after_predict * 100) if all_after_predict else 100.0

    overall_accuracy_after = (total_correct_after / total_expected * 100) if total_expected else 100.0
    overall_accuracy_before = (total_correct_before / total_expected * 100) if total_expected else 100.0

    return {
        "rows": rows,
        "trigger_before": dict(trigger_before),
        "trigger_after": dict(trigger_after),
        "leak_before": leak_before,
        "leak_after": leak_after,
        "overall_accuracy_before": overall_accuracy_before,
        "overall_accuracy_after": overall_accuracy_after,
        "precision_after": precision_after
    }


def write_report(output_path: str, dataset_path: str, result: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    lines = [
        "# H5/H6/H7 规则优化回放对比报告",
        "",
        f"- 生成时间：{datetime.now().isoformat()}",
        f"- 数据集：`{dataset_path}`",
        f"- 优化前整体识别准确率：`{result['overall_accuracy_before']:.2f}%`",
        f"- 优化后整体识别准确率：`{result['overall_accuracy_after']:.2f}%`",
        f"- 优化后H5/H6/H7识别精准率：`{result['precision_after']:.2f}%`",
        "",
        "## 漏检率对比",
        "",
        "| Rule | 优化前漏检率 | 优化后漏检率 |",
        "|---|---:|---:|"
    ]
    for rid in TARGET_RULES:
        lines.append(
            f"| {rid} | {result['leak_before'][rid]:.2f}% | {result['leak_after'][rid]:.2f}% |"
        )

    lines.extend(
        [
            "",
            "## 触发次数对比",
            "",
            "| Rule | 优化前触发次数 | 优化后触发次数 |",
            "|---|---:|---:|"
        ]
    )
    for rid in TARGET_RULES:
        lines.append(
            f"| {rid} | {result['trigger_before'].get(rid, 0)} | {result['trigger_after'].get(rid, 0)} |"
        )

    lines.extend(
        [
            "",
            "## 样本级结果",
            "",
            "| sample_id | track | expected | before | after | before_hit | after_hit |",
            "|---|---|---|---|---|---|---|"
        ]
    )
    for row in result["rows"]:
        lines.append(
            f"| {row['sample_id']} | {row['track']} | {row['expected']} | {row['before']} | {row['after']} | "
            f"{'Y' if row['before_hit'] else 'N'} | {'Y' if row['after_hit'] else 'N'} |"
        )

    with open(output_path, "w", encoding="utf-8") as file:
        file.write("\n".join(lines))


def main() -> None:
    args = parse_args()
    dataset = load_dataset(args.dataset)
    result = evaluate(dataset)
    write_report(args.output, args.dataset, result)
    print(f"报告已输出：{args.output}")
    print(f"优化后准确率：{result['overall_accuracy_after']:.2f}%")


if __name__ == "__main__":
    main()
