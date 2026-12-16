import sys

import pandas as pd


def main():
    if len(sys.argv) != 3:
        print("Usage: python compare_evals.py <before.jsonl> <after.jsonl>")
        sys.exit(1)

    # Each results file becomes a DataFrame (one row per case)
    before = pd.read_json(sys.argv[1], lines=True)
    after = pd.read_json(sys.argv[2], lines=True)

    print(f"Before: prompt={before['prompt_version'].iloc[0]} model={before['model'].iloc[0]}")
    print(f"After:  prompt={after['prompt_version'].iloc[0]} model={after['model'].iloc[0]}\n")

    # ----- 1. Overall averages, side by side -----
    metrics = ["check_pass_rate", "faithfulness", "helpfulness", "latency_ms", "total_tokens"]
    summary = pd.DataFrame({"before": before[metrics].mean(), "after": after[metrics].mean()})
    summary["change"] = summary["after"] - summary["before"]
    print("=== Overall ===")
    print(summary.round(2), "\n")

    # ----- 2. Pass rate per category (from Lesson 5: groupby) -----
    by_category = pd.DataFrame({
        "before": before.groupby("category")["check_pass_rate"].mean(),
        "after": after.groupby("category")["check_pass_rate"].mean(),
    })
    print("=== Pass rate by category ===")
    print(by_category.round(2), "\n")

    # ----- 3. Regressions: cases that passed before but fail now -----
    # merge joins the two tables on case_id, like a SQL JOIN
    merged = before[["case_id", "all_checks_passed"]].merge(
        after[["case_id", "all_checks_passed"]], on="case_id", suffixes=("_before", "_after"))
    regressions = merged[merged["all_checks_passed_before"] & ~merged["all_checks_passed_after"]]
    fixes = merged[~merged["all_checks_passed_before"] & merged["all_checks_passed_after"]]

    print(f"=== Regressions ({len(regressions)}) ===")
    for case_id in regressions["case_id"]:
        print(f"  ✗ {case_id}")
    print(f"\n=== Fixed ({len(fixes)}) ===")
    for case_id in fixes["case_id"]:
        print(f"  ✓ {case_id}")


if __name__ == "__main__":
    main()