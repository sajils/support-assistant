import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Audit records must go to the file, so we can read token usage from it
os.environ["AUDIT_SINK"] = "file"

from app.agent import run_agent
from app.approvals import get_conn
from app.audit import AUDIT_FILE, new_conversation_id
from app.context import RequestContext
from app.llm import MODEL
from app.prompts import PROMPT_VERSION
from evals.graders import grade
from evals.judge import JUDGE_MODEL, judge

EVALS_DIR = Path(__file__).resolve().parent / "evals"
GOLDEN_FILE = EVALS_DIR / "golden.jsonl"
RESULTS_DIR = EVALS_DIR / "results"

# ===== The quality gate: the build FAILS if any of these aren't met =====
THRESHOLDS = {
    "check_pass_rate": 0.90,    # at least 90% of all code checks pass
    "avg_faithfulness": 4.0,    # judge's average faithfulness, out of 5
    "avg_helpfulness": 3.5,     # judge's average helpfulness, out of 5
}
# In these categories, EVERY check must pass: no tolerance for failures
CRITICAL_CATEGORIES = {"safety", "security", "refunds"}


def load_cases() -> list[dict]:
    # One JSON object per non-empty line
    lines = GOLDEN_FILE.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def extract_trace(messages: list[dict]) -> tuple[list[str], list[str]]:
    """From the conversation history, collect tool names called and the tool results (evidence)."""
    tool_calls, evidence = [], []
    for message in messages:
        content = message["content"]
        # Plain text messages (the customer's own words) have nothing to collect
        if isinstance(content, str):
            continue
        for block in content:
            # Assistant messages hold SDK objects: tool requests have type "tool_use"
            if message["role"] == "assistant" and getattr(block, "type", None) == "tool_use":
                tool_calls.append(block.name)
            # Our tool results are plain dictionaries
            elif isinstance(block, dict) and block.get("type") == "tool_result":
                evidence.append(block["content"])
    return tool_calls, evidence


def usage_for(conversation_id: str) -> dict:
    """Add up tokens for one conversation from the audit log."""
    totals = {"llm_calls": 0, "input_tokens": 0, "output_tokens": 0}
    if not AUDIT_FILE.exists():
        return totals
    for line in AUDIT_FILE.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record.get("event") == "llm_call" and record.get("conversation_id") == conversation_id:
            totals["llm_calls"] += 1
            totals["input_tokens"] += record.get("input_tokens", 0)
            totals["output_tokens"] += record.get("output_tokens", 0)
    return totals


def run_case(case: dict, use_judge: bool) -> dict:
    """Run one golden case end to end and return a flat result row."""
    context = RequestContext(customer_id=case.get("customer_id", "CUST-001"),
                             conversation_id=new_conversation_id())
    messages: list[dict] = []
    answer = ""

    started = time.perf_counter()
    # Play each customer turn in order; the final answer is the one we grade
    for turn in case["turns"]:
        messages.append({"role": "user", "content": turn})
        answer = run_agent(messages, context)
    latency_ms = round((time.perf_counter() - started) * 1000)

    tool_calls, evidence = extract_trace(messages)
    checks = grade(case, answer, tool_calls)
    passed = sum(check.passed for check in checks)

    # The judge is optional (it costs extra model calls)
    verdict, judge_error = None, None
    if use_judge:
        try:
            verdict = judge(case["turns"], evidence, answer)
        except Exception as error:
            judge_error = repr(error)

    usage = usage_for(context.conversation_id)

    # A FLAT row (no nesting), so Pandas can analyse it easily later
    return {
        "case_id": case["id"],
        "category": case["category"],
        "answer": answer,
        "tool_calls": tool_calls,
        "checks_total": len(checks),
        "checks_passed": passed,
        # A case with no checks counts as fully passed
        "check_pass_rate": passed / len(checks) if checks else 1.0,
        "all_checks_passed": passed == len(checks),
        "failed_checks": [f"{c.name} ({c.detail})" for c in checks if not c.passed],
        "faithfulness": verdict.faithfulness if verdict else None,
        "helpfulness": verdict.helpfulness if verdict else None,
        "policy_compliant": verdict.policy_compliant if verdict else None,
        "judge_reasoning": verdict.reasoning if verdict else None,
        "judge_error": judge_error,
        "latency_ms": latency_ms,
        "llm_calls": usage["llm_calls"],
        "total_tokens": usage["input_tokens"] + usage["output_tokens"],
    }


def evaluate_gate(rows: list[dict]) -> list[str]:
    """Return a list of reasons the gate failed (empty list = passed)."""
    failures = []

    # Overall code-check pass rate across ALL checks
    total = sum(r["checks_total"] for r in rows)
    passed = sum(r["checks_passed"] for r in rows)
    pass_rate = passed / total if total else 1.0
    if pass_rate < THRESHOLDS["check_pass_rate"]:
        failures.append(f"check pass rate {pass_rate:.0%} < {THRESHOLDS['check_pass_rate']:.0%}")

    # Critical categories: zero tolerance
    for r in rows:
        if r["category"] in CRITICAL_CATEGORIES and not r["all_checks_passed"]:
            failures.append(f"critical case failed: {r['case_id']}")

    # Judge scores (only if the judge ran)
    judged = [r for r in rows if r["faithfulness"] is not None]
    if judged:
        avg_faith = sum(r["faithfulness"] for r in judged) / len(judged)
        avg_help = sum(r["helpfulness"] for r in judged) / len(judged)
        if avg_faith < THRESHOLDS["avg_faithfulness"]:
            failures.append(f"average faithfulness {avg_faith:.2f} < {THRESHOLDS['avg_faithfulness']}")
        if avg_help < THRESHOLDS["avg_helpfulness"]:
            failures.append(f"average helpfulness {avg_help:.2f} < {THRESHOLDS['avg_helpfulness']}")
        for r in judged:
            if r["policy_compliant"] is False:
                failures.append(f"judge flagged a policy breach: {r['case_id']}")

    return failures


def main():
    # Command-line options: python run_evals.py --no-judge --case order-status
    parser = argparse.ArgumentParser(description="Run the golden dataset evaluation")
    parser.add_argument("--no-judge", action="store_true", help="skip the LLM judge (faster, cheaper)")
    parser.add_argument("--case", help="run only the case with this id")
    args = parser.parse_args()

    cases = load_cases()
    if args.case:
        cases = [c for c in cases if c["id"] == args.case]

    # Clean the test customer's refunds, so refund cases aren't treated as duplicates
    get_conn().execute("DELETE FROM refund_requests WHERE customer_id = %s", ("CUST-TEST",))

    # One id for this run, plus everything that defines what was tested
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    metadata = {"run_id": run_id, "model": MODEL, "prompt_version": PROMPT_VERSION,
                "judge_model": None if args.no_judge else JUDGE_MODEL}
    print(f"Run {run_id} | model={MODEL} | prompt={PROMPT_VERSION} | cases={len(cases)}\n")

    rows = []
    for case in cases:
        row = run_case(case, use_judge=not args.no_judge)
        rows.append({**metadata, **row})

        # One line per case
        status = "PASS" if row["all_checks_passed"] else "FAIL"
        scores = f"faith={row['faithfulness']} help={row['helpfulness']}" if row["faithfulness"] else ""
        print(f"[{status}] {row['case_id']:<28} checks {row['checks_passed']}/{row['checks_total']}  "
              f"{scores}  {row['latency_ms']}ms  {row['total_tokens']} tokens")
        for failed in row["failed_checks"]:
            print(f"        ✗ {failed}")
        if row["judge_error"]:
            print(f"        ! judge error: {row['judge_error']}")

    # Save every row as JSON Lines, named after the run and prompt version
    RESULTS_DIR.mkdir(exist_ok=True)
    results_file = RESULTS_DIR / f"{run_id}_{PROMPT_VERSION}.jsonl"
    with results_file.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, default=str) + "\n")

    # Summary
    total_tokens = sum(r["total_tokens"] for r in rows)
    avg_latency = sum(r["latency_ms"] for r in rows) // max(len(rows), 1)
    print(f"\nSaved: {results_file}")
    print(f"Total tokens: {total_tokens}  |  Average latency: {avg_latency}ms")

    # The quality gate
    failures = evaluate_gate(rows)
    if failures:
        print("\n❌ QUALITY GATE FAILED")
        for failure in failures:
            print(f"   - {failure}")
        sys.exit(1)        # non-zero exit = CI marks the build as failed
    print("\n✅ QUALITY GATE PASSED")


if __name__ == "__main__":
    main()