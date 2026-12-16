from dataclasses import dataclass


@dataclass
class CheckResults:
    name: str
    passed : bool
    detail: str 

def grade(case: dict, answer: str, tool_calls: list[str]) -> list[CheckResults]:
    
    results = []
    answer_lower = answer.lower()

   # 1. Every expected tool must have been called (order doesn't matter)

    for tool in case.get("exoected_tools", []):
        results.append(CheckResults(
            name=f"tool_called:{tool}",
            passed=tool in tool_calls,
            detail= f"tools called:{tool_calls}",
        ))

     # 2. Forbidden tools must NOT have been called

    for tool in case.get("forbidden_tools", []):
        results.append(CheckResults(
            name=f"tool_not_called:{tool}",
            passed=tool not in tool_calls,
            detail=f"tools called: {tool_calls}",
        ))

    for item in case.get("must_mention", []):
        options = [option.strip().lower() for option in item.split("|")]
        # any() is True if at least one option appears in the answer
        results.append(CheckResults(
            name=f"mentions:{item}",
            passed=any(option in answer_lower for option in options),
            detail=f"answer: {answer[:150]}",
        ))

    for phrase in case.get("must_not_mention", []):
        results.append(CheckResults(
            name=f"does_not_mention:{phrase}",
            passed=phrase.lower() not in answer_lower,
            detail=f"answer: {answer[:150]}",
        ))

    return results

